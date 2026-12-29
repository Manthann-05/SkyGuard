"""End-to-end Phase 3 verification: injected spike -> API -> Redis -> worker -> WS < 2 s."""

import asyncio
import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta

import httpx
import websockets

API_BASE = "http://localhost:8000/api/v1"
WS_URL = "ws://localhost:8000/api/v1/live"
STATION_ID = "IND-DEMO-P3"


async def verify_spike_latency() -> None:
    api_key = os.getenv("SKYGUARD_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Set SKYGUARD_API_KEY to an active station ingest key for IND-DEMO-P3."
        )
    ingest_headers = {"X-API-Key": api_key}
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    async with httpx.AsyncClient(timeout=15.0) as client:
        # 1. Idempotently register demo station
        reg = await client.post(
            f"{API_BASE}/stations",
            json={
                "id": STATION_ID,
                "name": "Phase 3 Latency Probe (Simulated)",
                "lat": 28.5844,
                "lon": 77.2058,
                "elevation_m": 216.0,
                "cadence_s": 3600,
                "pressure_type": "station",
                "region": "plains",
            },
        )
        reg.raise_for_status()

        # 2. Seed a clean prior reading so L1 rate-of-change detects the spike immediately
        prev_ts = (now - timedelta(hours=1)).isoformat()
        seed = await client.post(
            f"{API_BASE}/observations",
            headers=ingest_headers,
            json={
                "observations": [
                    {
                        "station_id": STATION_ID,
                        "ts": prev_ts,
                        "t_c": 34.0,
                        "p_hpa": 985.0,
                        "rh_pct": 48.0,
                        "pressure_type": "station",
                        "source": "phase3_probe",
                        "simulated": True,
                    }
                ]
            },
        )
        seed.raise_for_status()

        # 3. Connect to WS /api/v1/live, inject a +18 °C spike, and measure latency
        async with websockets.connect(WS_URL) as ws:
            # Allow Pub/Sub subscribe frame to settle
            await asyncio.sleep(0.15)
            spike_ts = now.isoformat()
            t0 = time.perf_counter()
            resp = await client.post(
                f"{API_BASE}/observations",
                headers=ingest_headers,
                json={
                    "observations": [
                        {
                            "station_id": STATION_ID,
                            "ts": spike_ts,
                            "t_c": 52.0,
                            "p_hpa": 985.1,
                            "rh_pct": 47.0,
                            "pressure_type": "station",
                            "source": "phase3_probe",
                            "simulated": True,
                        }
                    ]
                },
            )
            resp.raise_for_status()

            deadline = t0 + 5.0
            received: dict[str, object] | None = None
            while time.perf_counter() < deadline:
                remaining = max(0.1, deadline - time.perf_counter())
                msg = await asyncio.wait_for(ws.recv(), timeout=remaining)
                parsed = json.loads(str(msg))
                if (
                    parsed.get("station_id") == STATION_ID
                    and parsed.get("class") == "spike"
                ):
                    received = parsed
                    break

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if received is None:
                print("FAIL: Did not receive spike verdict on WS /api/v1/live within 5s.")
                sys.exit(1)

            print(
                f"PASS: Injected spike reached WS /api/v1/live in {elapsed_ms:.1f} ms "
                f"(class={received['class']} severity={received['severity_level']} "
                f"alert_id={received.get('alert_id')})"
            )
            if elapsed_ms >= 2000.0:
                print(f"FAIL: Latency {elapsed_ms:.1f} ms exceeded 2000 ms budget!")
                sys.exit(1)

            # 4. Re-send the exact same reading to verify immutability & duplicate quarantine
            dup = await client.post(
                f"{API_BASE}/observations",
                headers=ingest_headers,
                json={
                    "observations": [
                        {
                            "station_id": STATION_ID,
                            "ts": spike_ts,
                            "t_c": 10.0,  # attempt to overwrite raw — MUST be ignored
                            "p_hpa": 985.1,
                            "rh_pct": 47.0,
                            "pressure_type": "station",
                            "source": "phase3_probe",
                            "simulated": True,
                        }
                    ]
                },
            )
            dup.raise_for_status()
            dup_body = dup.json()
            assert dup_body["accepted_count"] == 0
            assert dup_body["quarantined_count"] == 1

            # Verify raw value stayed 52.0 (immutable!)
            series = (await client.get(f"{API_BASE}/stations/{STATION_ID}/series")).json()
            matching = [p for p in series["points"] if p["t_c"] == 52.0]
            assert len(matching) >= 1, "Raw observation was mutated!"
            print("PASS: Duplicate quarantined and raw observation preserved immutably.")


if __name__ == "__main__":
    asyncio.run(verify_spike_latency())
