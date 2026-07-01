"""
RTSP Camera Screenshot Collector
--------------------------------
Takes screenshots from one or more RTSP cameras at a fixed interval and saves
them to the data folder.

Each camera stays open in a background thread that continuously reads frames
and keeps the most recent one in memory. When the interval elapses, the latest
frame of every camera is grabbed at once, so the screenshots are the frames
closest to that moment and are taken simultaneously.

All settings live in config.json (see config.example.json).

Two storage modes (storage_mode in config.json):
  - "flat"       : all screenshots together in the data folder.
  - "per_moment" : one subfolder per moment containing the screenshots
                   of all cameras for that moment.

Filename: <project>_<camera>_<YYYYMMDD>_<HHMMSS>.jpg
Example:  detection_left_front_20260701_143005.jpg
"""

import os

# Force RTSP over TCP (instead of UDP) so H.264/H.265 packets don't get lost,
# which otherwise causes corrupted frames and "Could not find ref with POC"
# decoder errors. stimeout (in microseconds) prevents a dead camera from
# blocking forever. These must be set before OpenCV opens any stream.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;5000000")
# Silence the noisy ffmpeg decoder warnings (keep only fatal messages).
os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "8")

import cv2
import time
import sys
import json
import threading
from datetime import datetime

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


class CameraStream:
    """Keeps an RTSP camera open and continuously holds its most recent frame.

    A background thread reads frames as fast as they arrive (buffer size 1),
    so the newest frame is always available with minimal delay. If the stream
    drops, the thread automatically tries to reconnect.
    """

    def __init__(self, cam, reconnect_delay=2.0, max_read_fails=50):
        self.name = cam["name"]
        self.url = cam["rtsp_stream"]
        self.reconnect_delay = reconnect_delay
        # Number of consecutive failed reads tolerated before reconnecting.
        # A few corrupted HEVC frames are normal and should not tear down the
        # stream, otherwise the held frame goes stale during the reconnect.
        self.max_read_fails = max_read_fails
        self._cap = None
        self._frame = None
        self._frame_time = None
        self._lock = threading.Lock()
        self._running = False
        self._thread = None

    def _open(self):
        cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _loop(self):
        self._cap = self._open()
        fails = 0
        while self._running:
            cap = self._cap
            if cap is None or not cap.isOpened():
                time.sleep(self.reconnect_delay)
                self._cap = self._open()
                fails = 0
                continue

            ret, frame = cap.read()
            if not ret or frame is None:
                # Tolerate transient decode hiccups; only reconnect when the
                # stream keeps failing (truly gone).
                fails += 1
                if fails >= self.max_read_fails:
                    cap.release()
                    self._cap = None
                    fails = 0
                else:
                    time.sleep(0.02)
                continue

            fails = 0
            with self._lock:
                self._frame = frame
                self._frame_time = time.time()

        if self._cap is not None:
            self._cap.release()

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def read(self):
        """Return (frame_copy, capture_time) of the most recent frame, or (None, None)."""
        with self._lock:
            if self._frame is None:
                return None, None
            return self._frame.copy(), self._frame_time

    def wait_for_first_frame(self, timeout=10.0):
        """Block until a first frame is available or the timeout passes."""
        start = time.time()
        while time.time() - start < timeout:
            with self._lock:
                if self._frame is not None:
                    return True
            time.sleep(0.2)
        return False

    def stop(self):
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=3)


def capture_moment(cfg, streams):
    """Grab the latest frame of every camera and save it for this moment."""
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

    # Read all latest frames first (fast, effectively simultaneous),
    # then write them to disk.
    grabbed = [(s, *s.read()) for s in streams]

    interval = cfg["screenshot_interval"]
    saved = 0
    for stream, frame, frame_time in grabbed:
        if frame is None:
            print(f"    ⚠️  No image from '{stream.name}'")
            continue
        age = max(0.0, now.timestamp() - frame_time) if frame_time else 0.0
        # Flag frames that are noticeably older than the interval (camera lagging).
        stale = " ⚠️ STALE" if age > max(interval, 2) else ""
        filename = f"{project}_{stream.name}_{timestamp}.jpg"
        filepath = os.path.join(target, filename)
        cv2.imwrite(filepath, frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
        print(f"    💾 {filename} (frame {age:.1f}s old){stale}")
        saved += 1

    print(f"  Moment {timestamp}: {saved}/{len(streams)} screenshots saved.")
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

    # Open every camera and keep it open in a background thread.
    streams = [CameraStream(cam) for cam in cams]
    for s in streams:
        s.start()

    print("\nConnecting to cameras (keeping streams open)...")
    ok = []
    for s in streams:
        connected = s.wait_for_first_frame(timeout=10)
        print(f"  -> {s.name}: {'✅ connected' if connected else '❌ no frame yet'}")
        ok.append(connected)

    if not any(ok):
        print("\n❌ No camera reachable. Check config.json and the network.")
        for s in streams:
            s.stop()
        sys.exit(1)
    if not all(ok):
        print("\n⚠️  Not all cameras are connected yet; they will keep retrying in the background.")

    print(f"\n🚀 Service started! Screenshots every {cfg['screenshot_interval']} seconds.")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            capture_moment(cfg, streams)
            print(f"  ⏳ Waiting {cfg['screenshot_interval']} seconds...\n")
            time.sleep(cfg["screenshot_interval"])
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        for s in streams:
            s.stop()
        print("Script stopped by user.")


if __name__ == "__main__":
    main()
