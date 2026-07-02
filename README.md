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

## Random sample

To grab a random selection of X images (for labeling, a test set, etc.), use
`random_sample.py`. It finds images whether they are stored `flat` or inside
`per_moment` subfolders (searched recursively) and copies (or moves) them into
an output folder. Edit the SETTINGS block at the top and run:

```bash
python random_sample.py
```

Or override from the command line:

```bash
python random_sample.py 50                     # 50 random images
python random_sample.py 100 --output E:/sample # to a specific folder
python random_sample.py 50 --move              # move instead of copy
python random_sample.py 50 --seed 42           # reproducible selection
python random_sample.py 50 --dry-run           # preview, change nothing
```

| Option | Meaning |
|--------|---------|
| `COUNT` / positional number | How many images to pick. |
| `--copy` | Copy files (default). |
| `--move` | Move files out of the data folder. |
| `--output <folder>` | Destination folder for the sample. |
| `--seed <int>` | Fixed random seed (same selection every run). |
| `--dry-run` | Show what would be picked without changing anything. |

## Private masks (hiding parts of the view)

Each camera has a fixed perspective, so you can define black shapes over the areas
you do not want to share (a "private mask"). Shapes are polygons made of points,
so you can cover irregular areas precisely. This is a two-step workflow:

**1. Define the masks — `mask_editor.py`** (small customtkinter GUI):

```bash
python mask_editor.py
```

- Pick a camera from the dropdown.
- Load a frame: **Grab from camera** (live RTSP) or **Load image...**, or the
  newest saved image for that camera is loaded automatically.
- **Click** to place the points of a polygon. **Double-click** to finish the
  shape. **Right-click** inside a finished shape to delete it (or right-click
  while drawing to remove the last point). `Esc` cancels the current shape.
- **Save** writes the shapes to `settings/masks.json`.

Shapes are stored as polygons of normalized points (0..1) per camera, so they
stay correct at any resolution.

**2. Export masked copies — `export_masked.py`**:

```bash
python export_masked.py                 # -> export/, structure preserved
python export_masked.py --output E:/out # to a specific folder
python export_masked.py --input sample  # mask the random sample instead of data/
python export_masked.py --flat          # ignore subfolders, write flat
python export_masked.py --dry-run       # preview, write nothing
```

It reads `settings/masks.json`, fills a solid black polygon into the masked areas
of each camera and writes the copies to the output folder. The camera of each image
is detected from its filename, so it works for both `flat` and `per_moment`
layouts. Images without a mask are exported unchanged. By default it reads the
data folder; point `--input` at another folder (e.g. `sample`) to mask a random
sample instead.

| Option | Meaning |
|--------|---------|
| `INPUT` / `--input <folder>` | Source folder to read from (default: the data folder). |
| `OUTPUT` / `--output <folder>` | Destination folder (default `export`). |
| `PRESERVE_STRUCTURE` / `--flat` / `--keep-structure` | Keep per_moment subfolders or write flat. |
| `--dry-run` | Show what would happen without writing. |

## Important

`settings/config.json` (with camera passwords), your personal
`settings/masks.json`, and the `data/`, `sample/` and `export/` folders are
**not** uploaded to GitHub — see `.gitignore`. The shared example files
(`settings/config.example.json`, `settings/masks.example.json`) are committed as
templates; copy them and fill in your own details.
