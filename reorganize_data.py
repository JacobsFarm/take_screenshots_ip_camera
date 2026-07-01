"""
Reorganize collected screenshots between the two storage layouts.

  flat        : all images together in the data folder
                data/detection_left_front_20260701_143005.jpg

  per_moment  : one subfolder per moment, holding all cameras of that moment
                data/detection_20260701_143005/detection_left_front_20260701_143005.jpg

Works in either direction. By default it MOVES the existing data in-place; it can
also COPY (leaving the source untouched) and write to a separate OUTPUT folder.
It does not touch config.json; it only reads it to find the data folder and
project name.

Easiest: edit the SETTINGS block near the top of this file and run:
  python reorganize_data.py

Or override the settings from the command line:
  python reorganize_data.py flat                       # move -> flat, in-place
  python reorganize_data.py per_moment                 # move -> per_moment, in-place
  python reorganize_data.py flat --copy                # copy -> flat, source kept
  python reorganize_data.py per_moment --output E:/out # write result to E:/out
  python reorganize_data.py flat --copy --output E:/out
  python reorganize_data.py flat --dry-run             # preview, change nothing

Options:
  --copy               copy files instead of moving them
  --move               move files (default)
  --output <folder>    destination folder (default: the data folder itself)
  --dry-run            show what would happen without changing anything
"""

import os
import re
import sys
import json
import shutil

# ========================================
# SETTINGS - EDIT HERE
# ========================================

# Target layout: "flat" or "per_moment"
MODE = "flat"

# What to do with the files: "move" or "copy" (copy keeps the source untouched)
OPERATION = "move"

# Destination folder. None = the data folder itself (in-place).
# Otherwise a path, e.g. "E:/output" or "data_flat".
OUTPUT = None

# True = only show what would happen, change nothing.
DRY_RUN = False

# Which config to read the data folder and project name from.
CONFIG_PATH = "settings/config.json"

# ========================================
# SCRIPT CODE - DO NOT EDIT BELOW HERE
# ========================================
# (Command-line arguments, if given, override the settings above.
#  See the module docstring for the CLI usage.)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Timestamp as written by the collector: YYYYMMDD_HHMMSS
TIMESTAMP_RE = re.compile(r"(\d{8}_\d{6})")
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp"}


def resolve(path):
    """Make a path absolute, relative to this script if needed."""
    return path if os.path.isabs(path) else os.path.join(SCRIPT_DIR, path)


def load_settings(config_path):
    """Read data_folder and project_name from the config."""
    config_path = resolve(config_path)
    if not os.path.exists(config_path):
        print(f"❌ Config not found: {config_path}")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    data_folder = resolve(cfg.get("data_folder", "data"))
    project = cfg.get("project_name", "project")
    return data_folder, project


def find_images(root):
    """Return absolute paths of all image files under root (recursively)."""
    images = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if os.path.splitext(name)[1].lower() in IMAGE_EXTS:
                images.append(os.path.join(dirpath, name))
    return images


def moment_of(filename):
    """Extract the YYYYMMDD_HHMMSS moment from a filename, or None."""
    m = TIMESTAMP_RE.search(filename)
    return m.group(1) if m else None


def transfer(src, dst, operation, dry_run):
    """Move or copy src -> dst, guarding against overwriting a different file."""
    if os.path.abspath(src) == os.path.abspath(dst):
        return False
    if os.path.exists(dst):
        print(f"    ⚠️  Skip (target exists): {os.path.relpath(dst, SCRIPT_DIR)}")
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


def to_flat(dest_root, images, operation, dry_run):
    moved = 0
    for src in images:
        dst = os.path.join(dest_root, os.path.basename(src))
        moved += transfer(src, dst, operation, dry_run)
    return moved


def to_per_moment(dest_root, project, images, operation, dry_run):
    moved = 0
    skipped = 0
    for src in images:
        ts = moment_of(os.path.basename(src))
        if ts is None:
            print(f"    ⚠️  No timestamp in name, skipped: {os.path.basename(src)}")
            skipped += 1
            continue
        subfolder = os.path.join(dest_root, f"{project}_{ts}")
        dst = os.path.join(subfolder, os.path.basename(src))
        moved += transfer(src, dst, operation, dry_run)
    if skipped:
        print(f"  ({skipped} file(s) skipped because they had no timestamp)")
    return moved


def cleanup_empty_dirs(root, dry_run):
    """Remove empty subfolders left behind (never the root itself)."""
    removed = 0
    for dirpath, _dirs, _files in os.walk(root, topdown=False):
        if os.path.abspath(dirpath) == os.path.abspath(root):
            continue
        try:
            if not os.listdir(dirpath):
                print(f"    🗑️  remove empty folder: {os.path.relpath(dirpath, SCRIPT_DIR)}")
                if not dry_run:
                    os.rmdir(dirpath)
                removed += 1
        except OSError:
            pass
    return removed


def parse_args(argv):
    """Tiny argument parser. Starts from the SETTINGS block; CLI args override."""
    operation = OPERATION
    output = OUTPUT
    dry_run = DRY_RUN
    positionals = []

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
            if i >= len(argv):
                print("❌ --output needs a folder argument.")
                sys.exit(1)
            output = argv[i]
        elif t.startswith("--output="):
            output = t.split("=", 1)[1]
        elif t.startswith("-"):
            print(f"❌ Unknown option: {t}")
            sys.exit(1)
        else:
            positionals.append(t)
        i += 1

    return operation, output, dry_run, positionals


def main():
    operation, output, dry_run, positionals = parse_args(sys.argv[1:])

    # Mode and config path come from the SETTINGS block, overridden by CLI args.
    mode = positionals[0] if positionals else MODE
    config_path = positionals[1] if len(positionals) > 1 else CONFIG_PATH

    if mode not in ("flat", "per_moment"):
        print(f"❌ Invalid mode: {mode} (use 'flat' or 'per_moment')")
        print("Usage: python reorganize_data.py [flat|per_moment] [config.json] "
              "[--copy|--move] [--output <folder>] [--dry-run]")
        sys.exit(1)

    source_root, project = load_settings(config_path)
    if not os.path.isdir(source_root):
        print(f"❌ Data folder not found: {source_root}")
        sys.exit(1)

    dest_root = resolve(output) if output else source_root
    in_place = os.path.abspath(dest_root) == os.path.abspath(source_root)

    images = find_images(source_root)
    print(f"Source folder : {source_root}")
    print(f"Dest folder   : {dest_root}" + ("  (in-place)" if in_place else ""))
    print(f"Operation     : {operation}")
    print(f"Target mode   : {mode}")
    print(f"Images found  : {len(images)}")
    if dry_run:
        print("DRY RUN - nothing will actually be changed.")
    print("-" * 50)

    if not images:
        print("Nothing to do.")
        return

    if not dry_run:
        os.makedirs(dest_root, exist_ok=True)

    if mode == "flat":
        moved = to_flat(dest_root, images, operation, dry_run)
    else:
        moved = to_per_moment(dest_root, project, images, operation, dry_run)

    # Only clean up empty source folders when we actually moved files out of them.
    removed = 0
    if operation == "move":
        removed = cleanup_empty_dirs(source_root, dry_run)

    verb = "copied" if operation == "copy" else "moved"
    print("-" * 50)
    print(f"✅ Done: {moved} file(s) {verb}, {removed} empty folder(s) removed.")
    if dry_run:
        print("   (dry run - re-run without --dry-run to apply)")


if __name__ == "__main__":
    main()
