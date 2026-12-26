# SkyGuard — Use Cases (SIH 2026 PS 26073)

> Initial outline created in Phase 1. Expand with evaluated case studies and Fault Lab walkthroughs in Phases 5–8.

1. **Extreme Heatwave with Sensor Offset (Mungeshpur-style reconstruction)** — distinguish a genuine regional heatwave from a localized +3 °C sensor step bias using spatial neighbour residuals.
2. **Cyclone Landfall False-Alarm Prevention** — keep genuine rapid pressure drops and saturation humidity (Biparjoy, Michaung, Remal) classified as `weather_event`, not sensor faults.
3. **Frozen / Stuck Sensor vs. Monsoon Saturation** — verify T and P motion before flagging RH held near 100%.
4. **Slow Calibration Drift** — detect 0.1 °C/day drift early using CUSUM on neighbour-adjusted residuals to prioritize preventive maintenance.
5. **Communication & Data Corruption** — quarantine duplicates, out-of-order packets, `-999` sentinels, and unit mix-ups before corrupting downstream forecasts.
6. **Smart Education & Fault Lab** — interactive browser-based ONNX demo allowing students and forecasters to inject faults and inspect evidence explanations.
