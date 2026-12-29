# SkyGuard ESP32-S3 Firmware

ESP-IDF firmware for the ESP32-S3 DevKitC-1. It samples a BME280, applies L0/L1 and the int8 L3
autoencoder, persists the original reading locally, and posts it to SkyGuard's authenticated
observation-ingest endpoint. The BME280 is demo-grade, not meteorological-grade equipment.

## Requirements and setup

- ESP-IDF 5.4.x with its ESP32-S3 toolchain and component manager.
- A registered SkyGuard station with a station-scoped active ingest key. Provision locally with
  `uv run --package skyguard-api skyguard-api provision-key --station-id <station-id>`.
- Register the station with `cadence_s=3600`; the firmware enforces hourly cadence to match the
  current L3 model's 24-point hourly window.
- A BME280 wired to 3.3 V, GND, SDA and SCL. Defaults are GPIO 8/9 and I2C address `0x76`;
  verify the DevKitC board pinout and sensor address before powering the board.
- A reachable SkyGuard API base URL ending in `/api/v1`, with HTTPS and a certificate chain trusted
  by ESP-IDF's certificate bundle. Unencrypted HTTP is disabled unless explicitly enabled for a
  trusted local-development network.

From this directory, set the target, configure the local credentials, build, and flash:

```powershell
idf.py set-target esp32s3
idf.py menuconfig
idf.py build
idf.py -p COM<n> flash monitor
```

In menuconfig, set Wi-Fi SSID/password, API URL, station ID, the one-time-provisioned station key,
sensor pins/address, and station elevation. The current model requires an hourly sample interval;
the Kconfig default is 3600 seconds. `sdkconfig` contains credentials and is intentionally ignored
by Git. Never commit or share it. The raw station key is not printed by firmware.

## Runtime and data handling

- A plausible UTC clock is required before a sample is timestamped. If network time is unavailable
  but the retained clock is plausible, sampling may continue offline; after a cold boot without a
  trustworthy clock, no observation is fabricated.
- Each real sensor reading is appended and synced to the SPIFFS queue before network transmission.
  The queue does not auto-format, stops accepting samples at 70% partition use, retries the same
  timestamped record, and removes it only after HTTP 202. Any other status or local queue error is
  logged as a failure and the record is retained.
- The L1 history and hourly L3 warmup are kept in RTC memory across deep sleep. L3 stays not-ready
  until there are 24 hourly observations; a cold reset therefore needs about 23 hours of new hourly
  samples before a complete window exists. A gap exceeding 90 minutes invalidates the L3 window.
- The checked-in L3 model and its calibration are simulated. Do not use its verdicts for operational
  weather decisions until it is retrained and validated on suitable real station data.

SPIFFS provides local store-and-forward, not a guarantee against flash wear or power-loss
corruption. Inspect device logs and storage health during deployment; size the partition and sample
cadence for the expected offline period.

## Validation status

Run the host-native edge-rule checks with:

```powershell
uv run pytest -q ml/tests/test_esp32_edge_core.py
```

These compile and exercise the pure edge pipeline with a native C++ compiler. They do not compile
the ESP-IDF application or emulate the sensor, Wi-Fi, flash queue, TLS, or physical sleep behavior.
An ESP-IDF build, flash/ingest test, power-loss test, and measured latency/energy checks are still
required on the selected board before production deployment. The model's simulated-data status and
the BME280's demo-grade accuracy are independent production blockers.

For an API load run, prepare a local credential JSON file containing one registered test station and
its active station-scoped key per entry. Keep this secret-bearing file out of Git. The generator
labels every request as simulated and defaults to local targets:

```powershell
uv run python scripts/load_test_ingest.py `
  --base-url http://127.0.0.1:8000/api/v1 `
  --credentials .\load-stations.json `
  --station-count 500 `
  --duration-seconds 60
```

For 5,000 readings/minute, provide 5,000 registered test stations and keys. HTTPS staging targets
require `--allow-remote`; never aim this write test at production. The command reports measured
HTTP-202 acceptance, failures, request-rate and p95 request latency. No scale or latency target is
claimed until it is run against a provisioned deployment and its output is retained.

To measure client-observed ingest-to-verdict latency at the PRD's 500-station target, add
`--measure-verdict-latency`. The runner polls the latest verdict for each station until the matching
observation timestamp appears or `--verdict-timeout-seconds` expires; the p95 includes up to one
poll interval of observation delay. Run this only with the API and worker active in a dedicated test
environment.
