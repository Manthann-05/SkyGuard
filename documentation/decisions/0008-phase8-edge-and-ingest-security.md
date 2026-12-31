# ADR 0008: Phase 8 Edge and Ingest Security

- **Status:** Accepted
- **Date:** 2026-12-30

## Context

Phase 8 adds an ESP32-S3 edge path and reliable ingestion while preserving raw observations.
The existing ingest endpoint has no station authentication, and the L3 source model and generated
edge model are based on simulated data.

## Decisions

1. Use ESP-IDF with Espressif TensorFlow Lite Micro on ESP32-S3. Store the generated int8 L3 model
   and its source hash and quantization metadata with the firmware.
2. Scope each device credential to one station. Generate high-entropy `sg_live_` keys in a local
   operator CLI, store only HMAC-SHA256 hashes using `API_KEY_PEPPER`, show the raw key once, and
   require it on observation ingest. Production configuration must provide a non-placeholder
   pepper of at least 32 characters.
3. Retain real sensor readings in a wear-levelled local queue until the API accepts them. Retry the
   same timestamped readings after connectivity returns; sensor or network failures must be
   surfaced, never converted into fabricated readings or success-shaped responses.
4. Mark the current L3 model and generated calibration inputs as simulated. The BME280 remains
   demo-grade, and operational weather decisions remain gated on real-data validation.
5. Treat ESP-IDF compilation and board measurements as separate acceptance checks; do not claim
   either until the selected board and toolchain are available and the measurements are recorded.
6. Require one observation per hour for the current 24-sample L3 model. Keep the firmware cadence
   fixed at 3600 seconds until variable-cadence resampling is implemented and parity-tested; L3
   remains not ready until it has 23 prior hourly observations plus the current one.
