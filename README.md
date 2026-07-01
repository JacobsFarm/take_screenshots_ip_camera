# RTSP Camera Screenshot Collector

Neemt op een vast interval screenshots van een of meerdere RTSP-camera's en
slaat deze op in de `data`-folder. Bedoeld om beelddata te verzamelen
(bijvoorbeeld voor herkenning/identificatie).

## Installatie

```bash
pip install -r requirements.txt
```

Vereist Python 3 met `opencv-python`.

## Configuratie

1. Kopieer `settings/config.example.json` naar `settings/config.json`.
2. Vul je eigen gegevens in.

```json
{
    "project_name": "afkalfhok",
    "screenshot_interval": 30,
    "storage_mode": "flat",
    "data_folder": "data",
    "jpeg_quality": 100,
    "cameras": [
        { "name": "linksvoor",  "rtsp_stream": "rtsp://admin:WACHTWOORD@192.168.178.26:554/h264Preview_01_sub", "enabled": true },
        { "name": "rechtsvoor", "rtsp_stream": "rtsp://admin:WACHTWOORD@192.168.178.27:554/h264Preview_01_sub", "enabled": false }
    ]
}
```

| Veld | Betekenis |
|------|-----------|
| `project_name` | Prefix vooraan elke bestandsnaam (bijv. `afkalfhok`). |
| `screenshot_interval` | Interval tussen momenten, in seconden. |
| `storage_mode` | `flat` of `per_moment` (zie hieronder). |
| `data_folder` | Map waarin opgeslagen wordt (standaard `data`). |
| `jpeg_quality` | JPEG-kwaliteit 0-100 (100 = beste). |
| `cameras[].name` | Cameranaam/plek, komt in de bestandsnaam (bijv. `linksvoor`). |
| `cameras[].rtsp_stream` | De RTSP-URL van de camera. |
| `cameras[].enabled` | `true` = camera actief, `false` = camera overslaan. Optioneel (standaard `true`). |

### Opslagmodi

- **`flat`** — alle screenshots los bij elkaar in `data/`:
  ```
  data/afkalfhok_linksvoor_20260701_143005.jpg
  data/afkalfhok_rechtsvoor_20260701_143005.jpg
  ```

- **`per_moment`** — per moment een submap met daarin alle camera's van dat moment:
  ```
  data/afkalfhok_20260701_143005/afkalfhok_linksvoor_20260701_143005.jpg
  data/afkalfhok_20260701_143005/afkalfhok_rechtsvoor_20260701_143005.jpg
  ```

### Bestandsnaam

```
<project>_<camera>_<JJJJMMDD>_<UUMMSS>.jpg
afkalfhok_linksvoor_20260701_143005.jpg
```

## Gebruik

```bash
python take_screenshots.py
```

Standaard leest het script `settings/config.json`. Met een ander config-bestand:

```bash
python take_screenshots.py pad/naar/andere_config.json
```

Het script test eerst alle verbindingen en begint daarna met het maken van
screenshots. Stop met `Ctrl+C`.

## Belangrijk

`settings/config.json` (met camerawachtwoorden) en de `data/`-map worden **niet**
naar GitHub geüpload — zie `.gitignore`.
