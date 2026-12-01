# FIELDLINE 3 — real-data disaster intelligence

Local-first public GIS and environmental intelligence, local real object detection, and surveyed georeferencing validation. No synthetic missions, no deployment configuration, no paid API keys. Chennai is the default map. This prototype is not an official emergency service and must not be used as the sole source of operational decisions.

## Start (Windows, macOS or Linux)

Use Python 3.10–3.12 and an isolated environment. Run these commands inside the extracted project:

```sh
python -m venv .venv
```
Windows PowerShell: `.\.venv\Scripts\Activate.ps1` (or use `.venv\Scripts\python.exe` directly). macOS/Linux: `source .venv/bin/activate`.

```sh
python -m pip install -r requirements-optional.txt
python setup_model.py
python server.py
```

Open http://127.0.0.1:8000 in Chrome or Edge. Install FFmpeg on PATH for broadly browser-compatible H.264 video output. The setup script downloads official YOLO11n weights once; internet is required. If you only need GIS/accuracy, skip installation and model setup, and run `python server.py` (inference will be disabled). Model runtime dependencies, especially PyTorch, are much larger than the web interface. CPU is default; `python server.py --device 0` requires compatible CUDA/PyTorch. For a trusted custom model use `python server.py --weights /path/to/local-model.pt`. Do not load untrusted model weights, which can execute code. Ultralytics is AGPL-3.0 or enterprise licensed; review obligations before distributing or using commercially. https://www.ultralytics.com/license

## Actual video workflow
1. In UAV analytics select an actual constant-frame-rate UAV video (max 250 MB, 10 minutes, approximately 4K). Optionally choose camera calibration JSON and exact recording start including timezone (e.g. ISO 8601 with +05:30). No fabricated time or coordinates are assigned to missing metadata.
2. Run model inference. Default YOLO11n COCO detects general objects such as people and vehicles. It is not a dedicated building/damage detector. Use a trained and licensed disaster-specific detector to add those classes. Results are probabilistic, not confirmation of trapped people or damage.
3. Review sampled-frame annotated MP4, download all observations and georeferenced JSON. Add georeferenced records to the map. Export CSV/GeoJSON from Reports. Counts are repeated frame observations, not unique objects. Bounding boxes use original input pixel coordinates, even though the playback video is downscaled to at most 1280 pixels on its long edge. The server retains one job; download results before replacing it or closing the server.
4. The inference subprocess processes one frame at a time with configurable stride and capped outputs (10,000 records), CPU default, one job at a time. Video upload is streamed to disk; files are held in a temporary directory and cleared on normal server exit. No upload to external inference providers. Local server listens only on loopback, rejects cross-origin POST, and serves only allowlisted outputs. It is not hardened for public hosting.

## Camera metadata and field validation

`camera.example.json` and `camera-moving.example.json` are calibration schema templates, NOT measured coordinates. Replace all values with actual camera intrinsics (pixels), dimensions, measured latitude/longitude, height above ground and calibrated yaw/pitch/roll. Zero angles: nadir with image top north; positive yaw clockwise, pitch and roll per projection functions in core.js/infer.py. For moving UAVs provide timestamped poses with seconds relative to clip start, strictly increasing, max pose gap tolerance (default 0.25 seconds). Nearest pose is used only within tolerance. No interpolation, terrain model or distortion correction; constant-frame-rate video required for frame timing. A stationary pose must explicitly set `stationary: true`.

In Georeferencing, use camera projection and manually enter independent surveyed coordinates, or import JSON array of pairs such as `{ "estimated": {"lat": ...,"lon": ...}, "actual": {"lat": ...,"lon": ...} }`. Alternatively each pair may supply `camera`, `x`, `y` instead of `estimated` to calculate the projection during validation. Use independent RTK/GNSS ground-control points with recorded survey method, not data used for calibration. Compare mean, RMSE, median, P95, maximum and count within 10 metres; download benchmark report. A result <=10 m applies ONLY to the supplied pairs. No real-world test dataset is bundled, and accuracy has not been independently verified. User-entered evidence requires review.

## Public data (free, provider limits apply)
- OpenStreetMap real street basemap via Leaflet, CDN with integrity checks; attribution shown. https://operations.osmfoundation.org/policies/tiles/
- NASA EOSDIS GIBS Terra MODIS and Suomi NPP VIIRS imagery; two date-selectable overlaid satellite acquisitions. Regional resolution, clouds and publication latency; not live streaming or building-level validation. https://nasa-gibs.github.io/gibs-api-docs/gis-usage/
- Open-Meteo current modeled conditions and GloFAS river discharge forecast, non-commercial free use; not observed flood depth. https://open-meteo.com/en/docs and https://open-meteo.com/en/docs/flood-api
- USGS M2.5+ recent earthquakes in India-region geographic box including neighboring countries. https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php
- Overpass real OSM hospitals and fire stations; user-triggered bounded query. Mapped facility availability is unknown. https://dev.overpass-api.de/overpass-doc/en/preface/commons.html
- OSRM via FOSSGIS public routing service, reasonable low-volume noncommercial usage only. User-triggered normal driving route, not live road closures or safe evacuation certification. https://routing.openstreetmap.de/about.html

Network requests disclose standard connection metadata and public selected region coordinates; routing also transmits entered coordinates. Do not submit sensitive locations without authorization. APIs may fail or be rate-limited. The UI displays errors rather than inventing results. No background tile prefetching. A production emergency system needs verified data providers, operational access controls and appropriate service agreements.

## Testing
`python build.py` builds the standalone HTML. `node --test test.cjs` runs 12 JavaScript unit tests; `python -m unittest test_infer.py test_pro.py` runs projection, moving pose and local server tests. `python smoke-test.py` runs offline Playwright/Chromium UI checks (requires Playwright + Chromium). `python smoke-pro.py` exercises the new accuracy and inference UI without network. Real model execution and public API end-to-end testing were blocked by the build environment's lack of external DNS/network access; test with actual video, verified calibration and survey data locally. Live GIS is implemented, not verified as operational in this environment. Automated flood/damage classification and embedded hardware benchmarking remain outside this release.
