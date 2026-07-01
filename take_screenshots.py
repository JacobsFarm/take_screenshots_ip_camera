"""
RTSP Camera Screenshot Collector
--------------------------------
Takes screenshots from one or more RTSP cameras at a fixed interval
and saves them to the data folder.

All settings live in config.json (see config.example.json).

Two storage modes (storage_mode in config.json):
  - "flat"       : all screenshots together in the data folder.
  - "per_moment" : one subfolder per moment containing the screenshots
                   of all cameras for that moment.

Filename: <project>_<camera>_<YYYYMMDD>_<HHMMSS>.jpg
Example:  afkalfhok_left_front_20260701_143005.jpg
"""

import cv2
import time
import os
import sys
import json
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

# Path to the configuration (can be overridden with an argument)
CONFIG_PATH = sys.argv[1] if len(sys.argv) > 1 else "settings/config.json"

# Base directory of this script, so relative paths always resolve correctly
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def load_config(path):
    """Load and validate config.json."""
    if not os.path.isabs(path):
        path = os.path.join(SCRIPT_DIR, path)

    if not os.path.exists(path):
        print(f"❌ Config not found: {path}")
        print("   Copy settings/config.example.json to settings/config.json and fill in your details.")
        sys.exit(1)

    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    # Default values
    cfg.setdefault("project_name", "project")
    cfg.setdefault("screenshot_interval", 30)
    cfg.setdefault("storage_mode", "flat")
    cfg.setdefault("data_folder", "data")
    cfg.setdefault("jpeg_quality", 100)
    cfg.setdefault("cameras", [])

    # Validation
    if cfg["storage_mode"] not in ("flat", "per_moment"):
        print(f"❌ Invalid storage_mode: {cfg['storage_mode']} (use 'flat' or 'per_moment')")
        sys.exit(1)

    if not cfg["cameras"]:
        print("❌ No cameras found in config.json (the 'cameras' field is empty).")
        sys.exit(1)

    for i, cam in enumerate(cfg["cameras"]):
        if not cam.get("name") or not cam.get("rtsp_stream"):
            print(f"❌ Camera {i} is missing a 'name' or 'rtsp_stream' in config.json.")
            sys.exit(1)
        cam.setdefault("enabled", True)

    if not enabled_cameras(cfg):
        print("❌ No camera has 'enabled': true in config.json.")
        sys.exit(1)

    return cfg


def enabled_cameras(cfg):
    """Return only the enabled cameras."""
    return [cam for cam in cfg["cameras"] if cam.get("enabled", True)]


def data_dir(cfg):
    """Absolute path to the data folder."""
    folder = cfg["data_folder"]
    if not os.path.isabs(folder):
        folder = os.path.join(SCRIPT_DIR, folder)
    return folder


def test_camera(cam):
    """Test the connection to a single camera."""
    name, url = cam["name"], cam["rtsp_stream"]
    print(f"  -> Testing camera '{name}' ...", end=" ", flush=True)
    try:
        cap = cv2.VideoCapture(url)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        time.sleep(2)
        if not cap.isOpened():
            cap.release()
            print("❌ no connection")
            return False
        ret, frame = cap.read()
        cap.release()
        if ret and frame is not None:
            h, w = frame.shape[:2]
            print(f"✅ OK ({w}x{h})")
            return True
        print("❌ connected but no image")
        return False
    except Exception as e:
        print(f"❌ error: {e}")
        return False


def capture_camera(cam, quality):
    """Grab a single frame from the camera. Returns the frame or None."""
    try:
        cap = cv2.VideoCapture(cam["rtsp_stream"])
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if not cap.isOpened():
            cap.release()
            return None
        ret, frame = cap.read()
        cap.release()
        return frame if ret else None
    except Exception as e:
        print(f"    Error on camera '{cam['name']}': {e}")
        return None


def capture_moment(cfg):
    """Take a screenshot from all cameras for this moment (in parallel)."""
    now = datetime.now()
    timestamp = now.strftime("%Y%m%d_%H%M%S")
    project = cfg["project_name"]
    quality = cfg["jpeg_quality"]

    # Determine target folder
    if cfg["storage_mode"] == "per_moment":
        target = os.path.join(data_dir(cfg), f"{project}_{timestamp}")
    else:  # flat
        target = data_dir(cfg)
    os.makedirs(target, exist_ok=True)

    cams = enabled_cameras(cfg)

    # Grab a frame from every camera at the same time using one thread per camera,
    # so all screenshots are taken simultaneously instead of one after another.
    with ThreadPoolExecutor(max_workers=len(cams)) as pool:
        frames = list(pool.map(lambda c: (c, capture_camera(c, quality)), cams))

    # Writing to disk afterwards keeps the actual capture moment aligned.
    saved = 0
    for cam, frame in frames:
        if frame is None:
            print(f"    ⚠️  No image from '{cam['name']}'")
            continue
        filename = f"{project}_{cam['name']}_{timestamp}.jpg"
        filepath = os.path.join(target, filename)
        cv2.imwrite(filepath, frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
        print(f"    💾 {filename}")
        saved += 1

    print(f"  Moment {timestamp}: {saved}/{len(cams)} screenshots saved.")
    return saved


def main():
    cfg = load_config(CONFIG_PATH)

    cams = enabled_cameras(cfg)
    disabled = len(cfg["cameras"]) - len(cams)

    print("RTSP Screenshot Collector")
    print("=" * 50)
    print(f"Project        : {cfg['project_name']}")
    print(f"Cameras active : {len(cams)}" + (f" ({disabled} disabled)" if disabled else ""))
    print(f"Interval       : {cfg['screenshot_interval']} s")
    print(f"Storage mode   : {cfg['storage_mode']}")
    print(f"Data folder    : {data_dir(cfg)}")
    print("=" * 50)

    # Test connections (enabled cameras only)
    print("\nTesting connections:")
    ok = [test_camera(cam) for cam in cams]
    if not any(ok):
        print("\n❌ No camera reachable. Check config.json and the network.")
        sys.exit(1)
    if not all(ok):
        print("\n⚠️  Not all cameras are reachable; the script will continue anyway.")

    print(f"\n🚀 Service started! Screenshots every {cfg['screenshot_interval']} seconds.")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            capture_moment(cfg)
            print(f"  ⏳ Waiting {cfg['screenshot_interval']} seconds...\n")
            time.sleep(cfg["screenshot_interval"])
    except KeyboardInterrupt:
        print("\nScript stopped by user.")


if __name__ == "__main__":
    main()
