"""Resilient Open-Meteo Historical Weather API downloader & parser.

Note (PRD §2): Open-Meteo historical data is modelled reanalysis, smoother than real sensors.
Always tagged source='open_meteo_reanalysis' — never use as the sole accuracy test.
"""

import json
import os
import time
from pathlib import Path
from typing import Any

import httpx
import pandas as pd

from skyguard_ml.types import PressureType, StationMeta

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"


def parse_open_meteo_json(payload: dict[str, Any], station_id: str) -> pd.DataFrame:
    """Parse Open-Meteo hourly JSON payload into SkyGuard canonical schema."""
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        raise ValueError("Open-Meteo payload missing 'hourly' object.")

    times = hourly.get("time")
    temps = hourly.get("temperature_2m")
    pressures = hourly.get("surface_pressure")
    rhs = hourly.get("relative_humidity_2m")
    if not (
        isinstance(times, list)
        and isinstance(temps, list)
        and isinstance(pressures, list)
        and isinstance(rhs, list)
    ):
        raise ValueError("Open-Meteo hourly payload missing required T/P/RH arrays.")

    if not (len(times) == len(temps) == len(pressures) == len(rhs)):
        raise ValueError("Open-Meteo hourly arrays have mismatched lengths.")

    df = pd.DataFrame(
        {
            "station_id": station_id,
            "ts": pd.to_datetime(times, utc=True, errors="coerce"),
            "t_c": pd.to_numeric(pd.Series(temps), errors="coerce"),
            "p_hpa": pd.to_numeric(pd.Series(pressures), errors="coerce"),
            "rh_pct": pd.to_numeric(pd.Series(rhs), errors="coerce"),
            "pressure_type": PressureType.STATION.value,
            "source": "open_meteo_reanalysis",
            "simulated": False,
        }
    )
    return df.dropna(subset=["ts"]).sort_values("ts").reset_index(drop=True)


def fetch_open_meteo_range(
    station: StationMeta,
    start_date: str,
    end_date: str,
    cache_dir: Path | None = None,
    *,
    force: bool = False,
    retries: int = 3,
    timeout_s: float = 30.0,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """Fetch hourly reanalysis T, surface_pressure (station), and RH for a station."""
    cache_path = (
        cache_dir / f"{station.id}_{start_date}_{end_date}.json" if cache_dir is not None else None
    )
    if cache_path is not None and cache_path.exists() and not force:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
        return parse_open_meteo_json(payload, station.id)

    params: dict[str, str | float] = {
        "latitude": station.lat,
        "longitude": station.lon,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": "temperature_2m,surface_pressure,relative_humidity_2m",
        "timezone": "UTC",
    }
    owns_client = client is None
    http = client or httpx.Client(timeout=timeout_s)
    last_error = "unknown"
    try:
        for attempt in range(1, retries + 1):
            try:
                resp = http.get(OPEN_METEO_ARCHIVE_URL, params=params)
                if resp.status_code in {429, 500, 502, 503, 504} and attempt < retries:
                    time.sleep(min(2.0**attempt, 8.0))
                    continue
                resp.raise_for_status()
                payload = resp.json()
                if not isinstance(payload, dict):
                    raise ValueError("Unexpected non-object JSON from Open-Meteo.")
                if cache_path is not None:
                    cache_path.parent.mkdir(parents=True, exist_ok=True)
                    tmp = cache_path.with_suffix(".json.tmp")
                    tmp.write_text(json.dumps(payload), encoding="utf-8")
                    os.replace(tmp, cache_path)
                return parse_open_meteo_json(payload, station.id)
            except (httpx.HTTPError, ValueError, OSError) as exc:
                last_error = str(exc)
                if attempt < retries:
                    time.sleep(min(2.0**attempt, 8.0))
        raise RuntimeError(f"Failed Open-Meteo fetch for {station.id}: {last_error}")
    finally:
        if owns_client:
            http.close()
