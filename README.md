# RTSP Camera Screenshot Collector

Takes screenshots from one or more RTSP cameras at a fixed interval and saves
them to the `data` folder. Intended for collecting image data.

Each camera stays open in a background thread that continuously reads frames and
keeps the most recent one in memory. When the interval elapses, the latest frame
of every camera is grabbed at once, so all screenshots are taken simultaneously
and are the frames closest to that moment (no reconnect delay, no stale buffered
frames). Cameras that drop out reconnect automatically.

## Installation

```bash
pip install -r requirements.txt
```

Requires Python 3 with `opencv-python`.

## Configuration

1. Copy `settings/config.example.json` to `settings/config.json`.
2. Fill in your own details.

```json
{
    "project_name": "detection",
    "screenshot_interval": 30,
    "storage_mode": "flat",
    "data_folder": "data",
    "jpeg_quality": 100,
    "cameras": [
        { "name": "left_front",  "rtsp_stream": "rtsp://admin:PASSWORD@192.168.178.26:554/h264Preview_01_sub", "enabled": true },
        { "name": "right_front", "rtsp_stream": "rtsp://admin:PASSWORD@192.168.178.27:554/h264Preview_01_sub", "enabled": false }
    ]
}
```

| Field | Meaning |
|-------|---------|
| `project_name` | Prefix at the start of every filename (e.g. `detection`). |
| `screenshot_interval` | Interval between moments, in seconds. |
| `storage_mode` | `flat` or `per_moment` (see below). |
| `data_folder` | Folder to save into (default `data`). |
| `jpeg_quality` | JPEG quality 0-100 (100 = best). |
| `cameras[].name` | Camera name/location, used in the filename (e.g. `left_front`). |
| `cameras[].rtsp_stream` | The RTSP URL of the camera. |
| `cameras[].enabled` | `true` = camera active, `false` = skip camera. Optional (default `true`). |

### Storage modes

- **`flat`** — all screenshots together in `data/`:
  ```
  data/afkalfhok_left_front_20260701_143005.jpg
  data/afkalfhok_right_front_20260701_143005.jpg
  ```

- **`per_moment`** — one subfolder per moment containing all cameras for that moment:
  ```
  data/afkalfhok_20260701_143005/afkalfhok_left_front_20260701_143005.jpg
  data/afkalfhok_20260701_143005/afkalfhok_right_front_20260701_143005.jpg
  ```

### Filename

```
<project>_<camera>_<YYYYMMDD>_<HHMMSS>.jpg
detection_left_front_20260701_143005.jpg
```

## Usage

```bash
python take_screenshots.py
```

By default the script reads `settings/config.json`. To use a different config file:

```bash
python take_screenshots.py path/to/other_config.json
```

The script first tests all connections and then starts taking screenshots.
Stop with `Ctrl+C`.

## Reorganizing existing data

`storage_mode` only affects newly saved screenshots. To convert data you already
collected between the two layouts (in either direction), use `reorganize_data.py`:

```bash
python reorganize_data.py flat                 # move -> flat, in-place
python reorganize_data.py per_moment           # move -> per_moment, in-place
python reorganize_data.py flat --copy          # copy instead of move (source kept)
python reorganize_data.py per_moment --output E:/out   # write result to a separate folder
python reorganize_data.py flat --copy --output E:/out
python reorganize_data.py flat --dry-run       # preview, change nothing
```

| Option | Meaning |
|--------|---------|
| `--move` | Move files (default). |
| `--copy` | Copy files instead of moving; the source stays untouched. |
| `--output <folder>` | Write the result to a separate folder (default: the data folder itself). |
| `--dry-run` | Show what would happen without changing anything. |

It groups files by the timestamp in their filename, so it works regardless of
underscores in project or camera names. It reads `settings/config.json` to find
the data folder and project name (pass a different config path as a second
argument if needed). When moving in-place it also removes the empty subfolders
afterwards.

## Important

`settings/config.json` (with camera passwords) and the `data/` folder are **not**
uploaded to GitHub — see `.gitignore`.
