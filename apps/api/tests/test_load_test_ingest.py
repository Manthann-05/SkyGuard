import json
from pathlib import Path

import httpx
import pytest

from skyguard_api.load_test_ingest import (
    StationCredential,
    load_credentials,
    run_load_test,
    validate_target,
)


def test_load_credentials_rejects_duplicate_station_ids(tmp_path: Path) -> None:
    path = tmp_path / "credentials.json"
    path.write_text(
        json.dumps(
            [
                {"station_id": "TEST-1", "api_key": "secret-1"},
                {"station_id": "TEST-1", "api_key": "secret-2"},
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="must be unique"):
        load_credentials(path)


def test_load_test_requires_explicit_remote_target_opt_in() -> None:
    with pytest.raises(ValueError, match="--allow-remote"):
        validate_target("https://staging.example.test/api/v1", allow_remote=False)
    assert (
        validate_target("https://staging.example.test/api/v1", allow_remote=True)
        == "https://staging.example.test/api/v1/"
    )


@pytest.mark.asyncio
async def test_load_test_sends_simulated_station_scoped_ingest() -> None:
    observed: list[dict[str, object]] = []

    async def respond(request: httpx.Request) -> httpx.Response:
        observed.append(
            {
                "api_key": request.headers["X-API-Key"],
                "payload": json.loads(request.content),
            }
        )
        return httpx.Response(202)

    summary = await run_load_test(
        "http://127.0.0.1:8000/api/v1",
        [StationCredential("LOAD-1", "station-secret", 120.0)],
        duration_seconds=0,
        concurrency=1,
        transport=httpx.MockTransport(respond),
    )

    assert summary.simulated
    assert summary.target_station_readings_per_minute == 1
    assert summary.accepted_requests == 1
    assert summary.failed_requests == 0
    assert observed[0]["api_key"] == "station-secret"
    payload = observed[0]["payload"]
    assert isinstance(payload, dict)
    observation = payload["observations"][0]
    assert observation["station_id"] == "LOAD-1"
    assert observation["simulated"] is True
    assert observation["source"] == "phase8_load_test"
