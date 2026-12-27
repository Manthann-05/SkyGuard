"""Resilient NOAA ISD global-hourly CSV downloader and parser.

Never mixes sea-level pressure (SLP) with station pressure (MA1).
Writes downloads atomically with retries, timeout guards, and SHA-256 checksums.
"""

import hashlib
import io
import os
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
import pandas as pd

from skyguard_ml.physics import rh_from_dew_point
from skyguard_ml.types import PressureType, StationMeta

NOAA_ISD_BASE_URL = "https://www.ncei.noaa.gov/data/global-hourly/access"


@dataclass(frozen=True, slots=True)
class DownloadResult:
    station_id: str
    year: int
    status: str  # downloaded | cached | skipped | failed
    path: Path | None = None
    sha256: str | None = None
    error: str | None = None


def _parse_isd_scaled(raw: object, scale: float = 10.0, sentinel: str = "9999") -> float | None:
    """Parse ISD signed scaled integer token (e.g. '+0285,1' -> 28.5)."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None
    text = str(raw).strip()
    if not text:
        return None
    value_part = text.split(",", 1)[0].strip()
    if not value_part or value_part.lstrip("+-") == sentinel:
        return None
    try:
        return int(value_part) / scale
    except ValueError:
        return None


def _parse_isd_ma1_station_pressure(raw: object) -> float | None:
    """Parse ISD MA1 field ('altimeter,q,station_p,q' -> station pressure in hPa)."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None
    parts = str(raw).strip().split(",")
    if len(parts) < 3:
        return None
    station_part = parts[2].strip()
    if not station_part or station_part == "99999":
        return None
    try:
        return int(station_part) / 10.0
    except ValueError:
        return None


def parse_noaa_isd_csv(
    csv_text: str,
    station_id: str,
    pressure_type: PressureType = PressureType.SEA_LEVEL,
) -> pd.DataFrame:
    """Parse NOAA ISD global-hourly CSV into SkyGuard canonical observation schema."""
    raw_df = pd.read_csv(io.StringIO(csv_text), dtype=str, low_memory=False)
    if "DATE" not in raw_df.columns:
        raise ValueError("NOAA ISD CSV missing required DATE column.")

    timestamps = pd.to_datetime(raw_df["DATE"], format="ISO8601", utc=True, errors="coerce")
    t_vals: list[float | None] = []
    p_vals: list[float | None] = []
    rh_vals: list[float | None] = []

    tmp_col = raw_df["TMP"] if "TMP" in raw_df.columns else pd.Series([None] * len(raw_df))
    dew_col = raw_df["DEW"] if "DEW" in raw_df.columns else pd.Series([None] * len(raw_df))
    slp_col = raw_df["SLP"] if "SLP" in raw_df.columns else pd.Series([None] * len(raw_df))
    ma1_col = raw_df["MA1"] if "MA1" in raw_df.columns else pd.Series([None] * len(raw_df))

    for tmp_raw, dew_raw, slp_raw, ma1_raw in zip(
        tmp_col, dew_col, slp_col, ma1_col, strict=True
    ):
        t_c = _parse_isd_scaled(tmp_raw, scale=10.0, sentinel="9999")
        td_c = _parse_isd_scaled(dew_raw, scale=10.0, sentinel="9999")
        p_hpa = (
            _parse_isd_scaled(slp_raw, scale=10.0, sentinel="99999")
            if pressure_type == PressureType.SEA_LEVEL
            else _parse_isd_ma1_station_pressure(ma1_raw)
        )
        rh_pct = rh_from_dew_point(t_c, td_c) if (t_c is not None and td_c is not None) else None
        t_vals.append(t_c)
        p_vals.append(p_hpa)
        rh_vals.append(rh_pct)

    out = pd.DataFrame(
        {
            "station_id": station_id,
            "ts": timestamps,
            "t_c": pd.array(t_vals, dtype="float64"),
            "p_hpa": pd.array(p_vals, dtype="float64"),
            "rh_pct": pd.array(rh_vals, dtype="float64"),
            "pressure_type": pressure_type.value,
            "source": "noaa_isd",
            "simulated": False,
        }
    )
    out = out.dropna(subset=["ts"]).sort_values("ts").reset_index(drop=True)
    return out


def download_station_year(
    station: StationMeta,
    year: int,
    out_dir: Path,
    *,
    force: bool = False,
    retries: int = 3,
    timeout_s: float = 30.0,
    client: httpx.Client | None = None,
) -> DownloadResult:
    """Download one station-year NOAA ISD CSV safely (atomic write + retries)."""
    if not station.noaa_isd_id:
        return DownloadResult(station_id=station.id, year=year, status="skipped")

    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{station.id}_{year}.csv"
    if target.exists() and not force:
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        return DownloadResult(
            station_id=station.id,
            year=year,
            status="cached",
            path=target,
            sha256=digest,
        )

    url = f"{NOAA_ISD_BASE_URL}/{year}/{station.noaa_isd_id}.csv"
    owns_client = client is None
    http = client or httpx.Client(timeout=timeout_s, follow_redirects=True)
    last_error = "unknown"
    try:
        for attempt in range(1, retries + 1):
            try:
                resp = http.get(url)
                if resp.status_code == 404:
                    return DownloadResult(
                        station_id=station.id,
                        year=year,
                        status="failed",
                        error=f"HTTP 404 not found: {url}",
                    )
                resp.raise_for_status()
                content = resp.content
                tmp_path = target.with_suffix(".csv.tmp")
                tmp_path.write_bytes(content)
                os.replace(tmp_path, target)
                digest = hashlib.sha256(content).hexdigest()
                return DownloadResult(
                    station_id=station.id,
                    year=year,
                    status="downloaded",
                    path=target,
                    sha256=digest,
                )
            except (httpx.HTTPError, OSError) as exc:
                last_error = str(exc)
                if attempt < retries:
                    time.sleep(min(2.0**attempt, 8.0))
        return DownloadResult(
            station_id=station.id,
            year=year,
            status="failed",
            error=last_error,
        )
    finally:
        if owns_client:
            http.close()
