# SkyGuard — Data Sources & Licences

## 1. Real External Sources (Downloaders implemented in `ml/src/skyguard_ml/data/`)
- **NOAA ISD (Integrated Surface Database)** — [AWS Open Data / NCEI](https://www.ncei.noaa.gov/data/global-hourly/access/)
  - Downloader: `download_noaa_isd.py` (retries, atomic `.tmp` writes, SHA-256 checksums).
  - Pressure handling: `SLP` explicitly tagged `pressure_type="sea_level"`; `MA1` station pressure explicitly tagged `pressure_type="station"`. Never mixed.
  - Humidity: Computed via Magnus-Tetens `rh_from_dew_point(t_c, td_c)` when RH is absent.
  - Licence: U.S. Government / NOAA public domain open data.
- **Open-Meteo Historical Weather API** — [archive-api.open-meteo.com](https://archive-api.open-meteo.com/v1/archive)
  - Downloader: `download_open_meteo.py` (cached, retry/backoff).
  - Tagged `source="open_meteo_reanalysis"`, `pressure_type="station"` (`surface_pressure`).
  - Usage limit: Modelled reanalysis is smoother than real sensors — used for climatology/backfill only, never as the sole accuracy test.
  - Licence: CC BY 4.0 (attribution required).
- **IMD AWS Feeds (Pluggable Adapter)**
  - Adapter: `imd_adapter.py` (`AwsFeedAdapter` protocol + `CsvAwsAdapter`). No hardcoded dependency on an unavailable live feed.

## 2. Indian Reference Station Manifest (`ml/src/skyguard_ml/data/stations.py`)
- 30 Indian meteorological reference stations across 4 regimes:
  - **Plains (9):** Safdarjung, Palam, Mungeshpur (held-out), Gurugram, Noida, Lucknow, Patna, Kolkata, Bhopal (held-out)
  - **Coast (8):** Mumbai Santacruz, Colaba, Panaji, Kochi, Thiruvananthapuram, Chennai, Visakhapatnam (held-out), Dwarka (held-out)
  - **Desert (6):** Jaisalmer, Jodhpur, Bikaner, Barmer, Churu (held-out), Bhuj
  - **Hills (7):** Shimla, Dehradun, Srinagar, Leh, Shillong, Gangtok, Ooty (held-out)

## 3. False-Alarm Event Suite (`ml/src/skyguard_ml/data/real_events.py`)
- Cyclone Biparjoy (2023-06-13 to 2023-06-17 UTC)
- Cyclone Michaung (2023-12-03 to 2023-12-06 UTC)
- Cyclone Remal (2024-05-25 to 2024-05-28 UTC)
- May 2024 North India Heatwave (2024-05-25 to 2024-05-31 UTC)
- Southwest Monsoon Onset 2024 (2024-05-30 to 2024-06-12 UTC)

## 4. Simulated Benchmark Data (`simulator.py` + `injector.py`)
- Offline reproducible runs generate synthetic multi-station weather with annual, 24 h, and 12 h tropical pressure tides, monsoon RH saturation, and seeded fault injections (`spike`, `frozen`, `drift`, `step_bias` incl. `+3.0 °C`, `noise_burst`, `comm_gap`, `corrupt`, plus duplicate/out-of-order packets).
- **Always labelled `simulated=True` / `data_mode="simulated"`.**

## 5. Planned Boundaries (Phase 7)
- **Survey of India** official boundaries — verify exact dataset file and attribution before embedding the 3D India relief map.
