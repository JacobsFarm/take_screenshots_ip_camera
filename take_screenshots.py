"""
RTSP Camera Screenshot Collector
--------------------------------
Neemt op een vast interval screenshots van een of meerdere RTSP-camera's
en slaat deze op in de data-folder.

Alle instellingen staan in config.json (zie config.example.json).

Twee opslagmodi (storage_mode in config.json):
  - "flat"       : alle screenshots los bij elkaar in de data-folder.
  - "per_moment" : per moment een submap met daarin de screenshots
                   van alle camera's van dat moment.

Bestandsnaam: <project>_<camera>_<JJJJMMDD>_<UUMMSS>.jpg
Bijvoorbeeld: afkalfhok_linksvoor_20260701_143005.jpg
"""

import cv2
import time
import os
import sys
import json
from datetime import datetime

# Pad naar de configuratie (kan overschreven worden met een argument)
CONFIG_PATH = sys.argv[1] if len(sys.argv) > 1 else "settings/config.json"

# Basis-map van dit script, zodat relatieve paden altijd kloppen
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def load_config(path):
    """Laad en valideer config.json."""
    if not os.path.isabs(path):
        path = os.path.join(SCRIPT_DIR, path)

    if not os.path.exists(path):
        print(f"❌ Config niet gevonden: {path}")
        print("   Kopieer settings/config.example.json naar settings/config.json en vul je gegevens in.")
        sys.exit(1)

    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    # Standaardwaarden
    cfg.setdefault("project_name", "project")
    cfg.setdefault("screenshot_interval", 30)
    cfg.setdefault("storage_mode", "flat")
    cfg.setdefault("data_folder", "data")
    cfg.setdefault("jpeg_quality", 100)
    cfg.setdefault("cameras", [])

    # Validatie
    if cfg["storage_mode"] not in ("flat", "per_moment"):
        print(f"❌ Ongeldige storage_mode: {cfg['storage_mode']} (gebruik 'flat' of 'per_moment')")
        sys.exit(1)

    if not cfg["cameras"]:
        print("❌ Geen camera's gevonden in config.json (veld 'cameras' is leeg).")
        sys.exit(1)

    for i, cam in enumerate(cfg["cameras"]):
        if not cam.get("name") or not cam.get("rtsp_stream"):
            print(f"❌ Camera {i} mist een 'name' of 'rtsp_stream' in config.json.")
            sys.exit(1)
        cam.setdefault("enabled", True)

    if not enabled_cameras(cfg):
        print("❌ Geen enkele camera staat op 'enabled': true in config.json.")
        sys.exit(1)

    return cfg


def enabled_cameras(cfg):
    """Geef alleen de ingeschakelde camera's terug."""
    return [cam for cam in cfg["cameras"] if cam.get("enabled", True)]


def data_dir(cfg):
    """Absoluut pad naar de data-folder."""
    folder = cfg["data_folder"]
    if not os.path.isabs(folder):
        folder = os.path.join(SCRIPT_DIR, folder)
    return folder


def test_camera(cam):
    """Test de verbinding met een enkele camera."""
    name, url = cam["name"], cam["rtsp_stream"]
    print(f"  → Test camera '{name}' ...", end=" ", flush=True)
    try:
        cap = cv2.VideoCapture(url)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        time.sleep(2)
        if not cap.isOpened():
            cap.release()
            print("❌ geen verbinding")
            return False
        ret, frame = cap.read()
        cap.release()
        if ret and frame is not None:
            h, w = frame.shape[:2]
            print(f"✅ OK ({w}x{h})")
            return True
        print("❌ verbonden maar geen beeld")
        return False
    except Exception as e:
        print(f"❌ fout: {e}")
        return False


def capture_camera(cam, quality):
    """Haal één frame op van de camera. Geeft het frame terug of None."""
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
        print(f"    Fout bij camera '{cam['name']}': {e}")
        return None


def capture_moment(cfg):
    """Neem van alle camera's een screenshot voor dit moment."""
    now = datetime.now()
    timestamp = now.strftime("%Y%m%d_%H%M%S")
    project = cfg["project_name"]
    quality = cfg["jpeg_quality"]

    # Bepaal doelmap
    if cfg["storage_mode"] == "per_moment":
        target = os.path.join(data_dir(cfg), f"{project}_{timestamp}")
    else:  # flat
        target = data_dir(cfg)
    os.makedirs(target, exist_ok=True)

    cams = enabled_cameras(cfg)
    saved = 0
    for cam in cams:
        frame = capture_camera(cam, quality)
        if frame is None:
            print(f"    ⚠️  Geen beeld van '{cam['name']}'")
            continue
        filename = f"{project}_{cam['name']}_{timestamp}.jpg"
        filepath = os.path.join(target, filename)
        cv2.imwrite(filepath, frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
        print(f"    💾 {filename}")
        saved += 1

    print(f"  Moment {timestamp}: {saved}/{len(cams)} screenshots opgeslagen.")
    return saved


def main():
    cfg = load_config(CONFIG_PATH)

    cams = enabled_cameras(cfg)
    disabled = len(cfg["cameras"]) - len(cams)

    print("RTSP Screenshot Collector")
    print("=" * 50)
    print(f"Project      : {cfg['project_name']}")
    print(f"Camera's aan : {len(cams)}" + (f" ({disabled} uitgeschakeld)" if disabled else ""))
    print(f"Interval     : {cfg['screenshot_interval']} s")
    print(f"Opslagmodus  : {cfg['storage_mode']}")
    print(f"Data-folder  : {data_dir(cfg)}")
    print("=" * 50)

    # Verbindingen testen (alleen ingeschakelde camera's)
    print("\nVerbindingen testen:")
    ok = [test_camera(cam) for cam in cams]
    if not any(ok):
        print("\n❌ Geen enkele camera bereikbaar. Controleer config.json en het netwerk.")
        sys.exit(1)
    if not all(ok):
        print("\n⚠️  Niet alle camera's zijn bereikbaar; het script gaat toch door.")

    print(f"\n🚀 Service gestart! Screenshots elke {cfg['screenshot_interval']} seconden.")
    print("Druk op Ctrl+C om te stoppen.\n")

    try:
        while True:
            capture_moment(cfg)
            print(f"  ⏳ Wachten {cfg['screenshot_interval']} seconden...\n")
            time.sleep(cfg["screenshot_interval"])
    except KeyboardInterrupt:
        print("\nScript gestopt door gebruiker.")


if __name__ == "__main__":
    main()
