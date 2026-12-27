from pathlib import Path

import httpx
import pandas as pd
import pytest

from skyguard_ml.data.download_noaa_isd import download_station_year, parse_noaa_isd_csv
from skyguard_ml.data.download_open_meteo import fetch_open_meteo_range, parse_open_meteo_json
from skyguard_ml.data.imd_adapter import CsvAwsAdapter
from skyguard_ml.data.stations import get_station_by_id
from skyguard_ml.types import PressureType


def test_parse_noaa_isd_slp_and_station_pressure() -> None:
    csv_text = (
        "DATE,TMP,DEW,SLP,MA1\n"
        '2024-05-29T09:00:00,"+0450,1","+0200,1","10012,1","10008,1,09820,1"\n'
        '2024-05-29T10:00:00,"+9999,9","+9999,9","99999,9","99999,9,99999,9"\n'
    )
    slp_df = parse_noaa_isd_csv(csv_text, "IND-DEL-SAFD", PressureType.SEA_LEVEL)
    assert len(slp_df) == 2
    assert slp_df.loc[0, "t_c"] == pytest.approx(45.0)
    assert slp_df.loc[0, "p_hpa"] == pytest.approx(1001.2)
    assert slp_df.loc[0, "pressure_type"] == "sea_level"
    assert slp_df.loc[0, "simulated"] is False or bool(slp_df.loc[0, "simulated"]) is False
    assert pd.isna(slp_df.loc[1, "t_c"])
    assert pd.isna(slp_df.loc[1, "p_hpa"])
    assert 15.0 < float(slp_df.loc[0, "rh_pct"]) < 35.0

    stp_df = parse_noaa_isd_csv(csv_text, "IND-DEL-SAFD", PressureType.STATION)
    assert stp_df.loc[0, "p_hpa"] == pytest.approx(982.0)
    assert stp_df.loc[0, "pressure_type"] == "station"


def test_download_noaa_isd_caching_and_404(tmp_path: Path) -> None:
    station = get_station_by_id("IND-DEL-SAFD")
    csv_body = "DATE,TMP,DEW,SLP\n2024-01-01T00:00:00,+0150,1,+0100,1,10150,1\n"

    def handler(request: httpx.Request) -> httpx.Response:
        if "2024" in str(request.url):
            return httpx.Response(200, text=csv_body)
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        first = download_station_year(station, 2024, tmp_path, client=client)
        assert first.status == "downloaded"
        assert first.sha256 is not None
        cached = download_station_year(station, 2024, tmp_path, client=client)
        assert cached.status == "cached"
        missing = download_station_year(station, 2020, tmp_path, client=client)
        assert missing.status == "failed"


def test_open_meteo_parser_and_retries(tmp_path: Path) -> None:
    payload = {
        "hourly": {
            "time": ["2024-05-29T00:00", "2024-05-29T01:00"],
            "temperature_2m": [34.5, 35.2],
            "surface_pressure": [982.1, 982.4],
            "relative_humidity_2m": [42.0, 40.0],
        }
    }
    df = parse_open_meteo_json(payload, "IND-DEL-SAFD")
    assert df["source"].iloc[0] == "open_meteo_reanalysis"
    assert df["pressure_type"].iloc[0] == "station"
    assert len(df) == 2

    calls = {"count": 0}

    def flaky(_req: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(503)
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(flaky)) as client:
        fetched = fetch_open_meteo_range(
            get_station_by_id("IND-DEL-SAFD"),
            "2024-05-29",
            "2024-05-29",
            cache_dir=tmp_path,
            client=client,
        )
    assert calls["count"] == 2
    assert len(fetched) == 2


def test_csv_aws_adapter_validates_columns() -> None:
    adapter = CsvAwsAdapter(ts_col="timestamp", t_col="temp", p_col="press", rh_col="hum")
    good = "timestamp,temp,press,hum\n2024-05-29T09:00:00Z,48.0,982.5,22.0\n"
    df = adapter.parse(good, "IND-IMD-01")
    assert len(df) == 1
    assert df["source"].iloc[0] == "imd_aws"
    with pytest.raises(ValueError, match="missing required columns"):
        adapter.parse("wrong,cols\n1,2\n", "IND-IMD-01")
