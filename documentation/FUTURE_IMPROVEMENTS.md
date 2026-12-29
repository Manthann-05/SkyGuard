# Future Improvements (Roadmap)

The following are candidate follow-on work, not claims about completed functionality. Prioritize
against PRD acceptance criteria, validated data, and deployment needs.

## Product and operations

- [ ] Complete role-based authentication and authorization for operator/viewer workflows.
- [ ] Add alert acknowledgement/feedback workflows with auditable user identity.
- [ ] Improve station onboarding, key rotation, and device status visibility.
- [ ] Expand operator guidance and accessibility checks across all screens.

## Data and model validation

- [ ] Obtain suitable real AWS observations and labels for training and held-out evaluation.
- [ ] Evaluate all specified cyclone, heatwave, monsoon, and station fault cases on real observations.
- [ ] Improve step-bias/drift detection and meet PRD event-level F1 targets before operational use.
- [ ] Add variable-cadence resampling with tested edge/browser/server parity.
- [ ] Add model registry/version promotion and rollback controls.

## Edge and reliability

- [ ] Build with supported ESP-IDF/esp-tflite-micro toolchains and test on ESP32-S3 hardware.
- [ ] Measure inference latency, energy, deep-sleep draw, flash endurance, and offline queue recovery.
- [ ] Add a power-loss-safe queue format and explicit queue-corruption recovery procedure.
- [ ] Consider a meteorological-grade sensor interface for deployment beyond demonstrations.

## Scale and security

- [ ] Run and retain reproducible 500-station latency and 5,000-station throughput test results.
- [ ] Add production TLS termination, secrets management, access control, monitoring, and backups.
- [ ] Add API rate limits and authorization for non-ingest management/query endpoints.
- [ ] Extend observability with request correlation, worker lag, queue depth, and alert latency.
