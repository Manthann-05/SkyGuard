# External Data & Integrations

SkyGuard has no requirement for a live IMD feed. Data source adapters and optional integrations are
kept separate from the core ingest path.

---

## Weather data sources

### NOAA Integrated Surface Database (ISD)

- Implemented downloader: `ml/src/skyguard_ml/data/download_noaa_isd.py`
- Source: [NOAA NCEI Global Hourly](https://www.ncei.noaa.gov/data/global-hourly/access/)
- Parser distinguishes sea-level pressure (`SLP`) from station pressure (`MA1`); pressure types
  must not be mixed.
- Missing humidity may be derived from temperature and dew point using the guarded Magnus-Tetens
  conversion.

### Open-Meteo Historical Archive

- Implemented downloader: `ml/src/skyguard_ml/data/download_open_meteo.py`
- Source: [Open-Meteo Archive API](https://archive-api.open-meteo.com/v1/archive)
- Records are tagged as reanalysis/model data. They are useful for climatology/backfill, not as the
  only accuracy evaluation source because reanalysis is smoother than sensor observations.
- Follow the provider's current attribution and usage requirements.

### IMD station feeds

`ml/src/skyguard_ml/data/imd_adapter.py` defines a pluggable adapter/protocol and CSV adapter. No
unavailable live IMD feed is hard-coded as a dependency.

## Inference integrations

- **ONNX Runtime Web:** browser-side Fault Lab model inference.
- **TensorFlow Lite Micro:** ESP32 int8 L3 model inference.
- **Optional station explanation:** controlled by `ASK_STATION_ENABLED` and `LLM_API_KEY`; disabled
  by default.

## Internal services

- **Redis Streams:** accepted observations for worker processing.
- **Redis Pub/Sub:** live verdict delivery to WebSocket clients.
- **PostgreSQL/TimescaleDB:** persistent station, observation, and derived pipeline data.

## Data provenance

The seeded simulator and fault injector produce explicitly simulated observations. The current edge
model and calibration data are also simulated. See [`../docs/data-sources.md`](../docs/data-sources.md)
and [`../docs/model-card.md`](../docs/model-card.md) for source and evaluation details.
