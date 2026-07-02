"""
Export images with the private masks burned in.

Reads settings/masks.json (created with mask_editor.py) and fills a solid black
polygon over the masked areas of each camera, then writes the result to an output
folder. Images without a mask for their camera are exported unchanged.

Works whether the data is stored flat or in per_moment subfolders. The camera of
each image is detected from its filename (<project>_<camera>_<timestamp>.jpg).

Easiest: edit the SETTINGS block below and run:
  python export_masked.py

Or override from the command line:
  python export_masked.py --output E:/export
  python export_masked.py --input sample    # mask the random sample instead
  python export_masked.py --flat            # ignore subfolders, export flat
  python export_masked.py --dry-run

By default it reads the data folder from config.json; use --input (or the INPUT
setting) to mask another folder, e.g. the "sample" folder from random_sample.py.

Requires: opencv-python
"""

import os
import re
import sys
import json

# ========================================
# SETTINGS - EDIT HERE
# ========================================

# Where to read images from. None = the data folder from config.json.
# Set to another folder to mask e.g. a random sample, like "sample".
INPUT = "Sample"

# Where to write the masked copies.
OUTPUT = "export"

# Keep the per_moment subfolder structure (True) or write everything flat (False).
PRESERVE_STRUCTURE = True

# Config and masks files.
CONFIG_PATH = "settings/config.json"
MASKS_PATH = "settings/masks.json"

# True = only report what would happen, write nothing.
DRY_RUN = False

# ========================================
# SCRIPT CODE - DO NOT EDIT BELOW HERE
# ========================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp"}
TIMESTAMP_RE = re.compile(r"\d{8}_\d{6}")

try:
    import cv2
    import numpy as np
except ImportError:
    print("❌ Missing dependency: opencv-python  (pip install opencv-python)")
    sys.exit(1)


def resolve(path):
    return path if os.path.isabs(path) else os.path.join(SCRIPT_DIR, path)


def load_json(path, required=True):
    path = resolve(path)
    if not os.path.exists(path):
        if required:
            print(f"❌ File not found: {path}")
            sys.exit(1)
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def find_images(root):
    images = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if os.path.splitext(name)[1].lower() in IMAGE_EXTS:
                images.append(os.path.join(dirpath, name))
    return images


def camera_of(filename, project, cameras):
    """Detect which camera a filename belongs to (longest matching name wins)."""
    for cam in cameras:
        prefix = f"{project}_{cam}_"
        if filename.startswith(prefix):
            return cam
    return None


def _to_polygon(shape):
    """Accept a polygon (list of [x, y]) or an old-style rect [x1, y1, x2, y2]."""
    if len(shape) == 4 and all(isinstance(v, (int, float)) for v in shape):
        x1, y1, x2, y2 = shape
        return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]
    return shape


def apply_mask(img, shapes):
    """Fill solid black polygons (normalized coords) onto a BGR image."""
    h, w = img.shape[:2]
    for shape in shapes:
        poly = _to_polygon(shape)
        pts = np.array([[int(p[0] * w), int(p[1] * h)] for p in poly], dtype=np.int32)
        if len(pts) >= 3:
            cv2.fillPoly(img, [pts], (0, 0, 0))
    return img


def parse_args(argv):
    input_folder = INPUT
    output = OUTPUT
    preserve = PRESERVE_STRUCTURE
    dry_run = DRY_RUN
    i = 0
    while i < len(argv):
        t = argv[i]
        if t == "--flat":
            preserve = False
        elif t == "--keep-structure":
            preserve = True
        elif t == "--dry-run":
            dry_run = True
        elif t in ("--input", "-i"):
            i += 1
            if i >= len(argv):
                print("❌ --input needs a folder argument.")
                sys.exit(1)
            input_folder = argv[i]
        elif t.startswith("--input="):
            input_folder = t.split("=", 1)[1]
        elif t in ("--output", "-o"):
            i += 1
            if i >= len(argv):
                print("❌ --output needs a folder argument.")
                sys.exit(1)
            output = argv[i]
        elif t.startswith("--output="):
            output = t.split("=", 1)[1]
        else:
            print(f"❌ Unknown argument: {t}")
            sys.exit(1)
        i += 1
    return input_folder, output, preserve, dry_run


def main():
    input_folder, output, preserve, dry_run = parse_args(sys.argv[1:])

    cfg = load_json(CONFIG_PATH)
    project = cfg.get("project_name", "project")
    quality = cfg.get("jpeg_quality", 100)
    cameras = [c["name"] for c in cfg.get("cameras", [])]
    # Longest names first so "left" never shadows "left_top".
    cameras.sort(key=len, reverse=True)

    masks = load_json(MASKS_PATH, required=False)
    # Source: an explicit input folder (e.g. the random sample) or the data folder.
    source_root = resolve(input_folder) if input_folder else resolve(cfg.get("data_folder", "data"))
    dest_root = resolve(output)

    if not os.path.isdir(source_root):
        print(f"❌ Input folder not found: {source_root}")
        sys.exit(1)

    images = find_images(source_root)
    print(f"Input folder : {source_root}")
    print(f"Output folder: {dest_root}")
    print(f"Structure    : {'per_moment preserved' if preserve else 'flat'}")
    print(f"Masks loaded : {sum(len(v) for v in masks.values())} rectangle(s) "
          f"across {len([k for k, v in masks.items() if v])} camera(s)")
    print(f"Images found : {len(images)}")
    if dry_run:
        print("DRY RUN - nothing will be written.")
    print("-" * 50)

    if not images:
        print("Nothing to do.")
        return

    exported = masked = no_cam = 0
    for src in images:
        name = os.path.basename(src)
        cam = camera_of(name, project, cameras)
        shapes = masks.get(cam, []) if cam else []

        # Destination path
        if preserve:
            rel = os.path.relpath(src, source_root)
            dst = os.path.join(dest_root, rel)
        else:
            dst = os.path.join(dest_root, name)

        if cam is None:
            no_cam += 1

        tag = f"[mask x{len(shapes)}]" if shapes else "[copy]"
        print(f"    {tag} {name}")

        if not dry_run:
            img = cv2.imread(src)
            if img is None:
                print(f"    ⚠️  Could not read: {name}")
                continue
            if shapes:
                img = apply_mask(img, shapes)
                masked += 1
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            cv2.imwrite(dst, img, [cv2.IMWRITE_JPEG_QUALITY, quality])
        elif shapes:
            masked += 1
        exported += 1

    print("-" * 50)
    print(f"✅ Done: {exported} image(s) exported, {masked} masked.")
    if no_cam:
        print(f"   ⚠️  {no_cam} image(s) had no recognizable camera name (exported unchanged).")
    if dry_run:
        print("   (dry run - re-run without --dry-run to apply)")


if __name__ == "__main__":
    main()
