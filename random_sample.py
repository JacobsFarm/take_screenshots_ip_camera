"""
Pick a random sample of X images from the collected data.

Works no matter how the data is stored: images inside per_moment subfolders
AND images saved flat in the data folder are both found (searched recursively).
The selected images are copied (or moved) into an output folder.

Easiest: edit the SETTINGS block below and run:
  python random_sample.py

Or override from the command line:
  python random_sample.py 50                      # 50 random images
  python random_sample.py 50 --move               # move instead of copy
  python random_sample.py 100 --output E:/sample  # to a specific folder
  python random_sample.py 50 --seed 42            # reproducible selection
  python random_sample.py 50 --dry-run            # preview, change nothing

Options:
  --copy               copy files (default)
  --move               move files out of the data folder
  --output <folder>    destination folder for the sample
  --seed <int>         fixed random seed (same selection every run)
  --dry-run            show what would be picked without changing anything
"""

import os
import sys
import json
import random
import shutil

# ========================================
# SETTINGS - EDIT HERE
# ========================================

# How many random images to pick.
COUNT = 100

# What to do with the picked files: "copy" or "move".
OPERATION = "copy"

# Output folder for the sample.
OUTPUT = "sample"

# Fixed random seed for a reproducible selection, or None for truly random.
SEED = None

# Which config to read the data folder from.
CONFIG_PATH = "settings/config.json"

# ========================================
# SCRIPT CODE - DO NOT EDIT BELOW HERE
# ========================================
# (Command-line arguments, if given, override the settings above.)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp"}


def resolve(path):
    """Make a path absolute, relative to this script if needed."""
    return path if os.path.isabs(path) else os.path.join(SCRIPT_DIR, path)


def load_data_folder(config_path):
    """Read the data_folder from the config."""
    config_path = resolve(config_path)
    if not os.path.exists(config_path):
        print(f"❌ Config not found: {config_path}")
        sys.exit(1)
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    return resolve(cfg.get("data_folder", "data"))


def find_images(root):
    """Return absolute paths of all image files under root (recursively)."""
    images = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if os.path.splitext(name)[1].lower() in IMAGE_EXTS:
                images.append(os.path.join(dirpath, name))
    return images


def transfer(src, dst, operation, dry_run):
    """Move or copy src -> dst, guarding against overwriting a different file."""
    if os.path.exists(dst):
        print(f"    ⚠️  Skip (target exists): {os.path.basename(dst)}")
        return False
    arrow = "=>" if operation == "copy" else "->"
    print(f"    {os.path.relpath(src, SCRIPT_DIR)}  {arrow}  {os.path.relpath(dst, SCRIPT_DIR)}")
    if not dry_run:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if operation == "copy":
            shutil.copy2(src, dst)
        else:
            shutil.move(src, dst)
    return True


def parse_args(argv):
    """Start from the SETTINGS block; CLI args override."""
    count = COUNT
    operation = OPERATION
    output = OUTPUT
    seed = SEED
    dry_run = False
    config_path = CONFIG_PATH

    i = 0
    while i < len(argv):
        t = argv[i]
        if t == "--copy":
            operation = "copy"
        elif t == "--move":
            operation = "move"
        elif t == "--dry-run":
            dry_run = True
        elif t in ("--output", "-o"):
            i += 1
            output = _need(argv, i, "--output")
        elif t.startswith("--output="):
            output = t.split("=", 1)[1]
        elif t == "--seed":
            i += 1
            seed = int(_need(argv, i, "--seed"))
        elif t.startswith("--seed="):
            seed = int(t.split("=", 1)[1])
        elif t.startswith("-"):
            print(f"❌ Unknown option: {t}")
            sys.exit(1)
        elif t.isdigit():
            count = int(t)
        else:
            config_path = t
        i += 1

    return count, operation, output, seed, dry_run, config_path


def _need(argv, i, name):
    if i >= len(argv):
        print(f"❌ {name} needs an argument.")
        sys.exit(1)
    return argv[i]


def main():
    count, operation, output, seed, dry_run, config_path = parse_args(sys.argv[1:])

    data_folder = load_data_folder(config_path)
    if not os.path.isdir(data_folder):
        print(f"❌ Data folder not found: {data_folder}")
        sys.exit(1)

    dest_root = resolve(output)
    images = find_images(data_folder)

    if seed is not None:
        random.seed(seed)

    if count >= len(images):
        print(f"⚠️  Requested {count}, but only {len(images)} images available - taking all of them.")
        picked = list(images)
        random.shuffle(picked)
    else:
        picked = random.sample(images, count)

    print(f"Data folder  : {data_folder}")
    print(f"Output folder: {dest_root}")
    print(f"Operation    : {operation}")
    print(f"Available    : {len(images)} images")
    print(f"Picking      : {len(picked)} images" + (f" (seed {seed})" if seed is not None else ""))
    if dry_run:
        print("DRY RUN - nothing will actually be changed.")
    print("-" * 50)

    if not picked:
        print("Nothing to do.")
        return

    if not dry_run:
        os.makedirs(dest_root, exist_ok=True)

    done = 0
    for src in picked:
        dst = os.path.join(dest_root, os.path.basename(src))
        done += transfer(src, dst, operation, dry_run)

    verb = "copied" if operation == "copy" else "moved"
    print("-" * 50)
    print(f"✅ Done: {done} image(s) {verb} to {dest_root}.")
    if dry_run:
        print("   (dry run - re-run without --dry-run to apply)")


if __name__ == "__main__":
    main()
