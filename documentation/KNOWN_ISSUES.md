# Known Issues & Limitations

This list distinguishes verified limitations from acceptance checks that have not yet been run.

## Model and domain validation

- The checked-in L3 source and TFLite model are trained/calibrated with simulated data. The model
  card records simulated Phase 4 evaluation well below the PRD event-F1 target; results are not
  evidence of operational accuracy.
- No suitable real-data model validation is established by the current repository checks.
- The current ESP32 firmware requires hourly cadence for the 24-point L3 window. Kconfig enforces a
  3600-second interval rather than resampling other cadences.

## Firmware and hardware

- The ESP-IDF application has not been built with ESP-IDF or run on the target board in the current
  validation record.
- Sensor acquisition, TLS, physical deep sleep, store-and-forward recovery, flash endurance,
  power-loss behavior, latency, and energy have not been measured on hardware.
- SPIFFS queueing retains records on handled failures, but flash wear and power-loss corruption
  remain risks; it is not a transactional database.
- BME280 hardware is explicitly demo-grade, not meteorological grade.

## Performance and deployment

- The load-test runner has unit/mock coverage, but no measured API/worker run at the PRD's 500 or
  5,000 station targets is recorded.
- Local Compose defaults are development-only. Production TLS termination, secret management,
  network policy, backups, and monitoring must be configured by the deployment.
- Compose health and startup behavior still depend on reachable PostgreSQL/TimescaleDB and Redis.

## Security boundaries

- Station API keys protect observation ingestion. Other station, verdict, alert, and health routes
  do not currently use the same authentication dependency; isolate or protect them at deployment.
- Do not place production secrets in `.env.example`, source control, or shared firmware config.

Review the model card, Phase 8 firmware README, and ADRs before using the system outside development
or demonstration environments.
