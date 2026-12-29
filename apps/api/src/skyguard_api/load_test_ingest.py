"""Send explicitly simulated station readings to a dedicated SkyGuard test environment."""

import argparse
import asyncio
import json
import math
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_MAX_STATIONS = 5000


@dataclass(frozen=True, slots=True)
class StationCredential:
    station_id: str
    api_key: str
    elevation_m: float = 0.0


@dataclass(frozen=True, slots=True)
class LoadSummary:
    simulated: bool
    target_station_readings_per_minute: int
    attempted_requests: int
    accepted_requests: int
    failed_requests: int
    elapsed_seconds: float
    requests_per_second: float
    p95_latency_ms: float | None
    status_counts: dict[str, int]
    request_error_counts: dict[str, int]


def load_credentials(path: Path) -> list[StationCredential]:
    try:
        raw: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read station credentials from {path}.") from exc
    if not isinstance(raw, list) or not raw:
        raise ValueError("Credentials must be a non-empty JSON array.")
    if len(raw) > _MAX_STATIONS:
        raise ValueError(f"Credentials may contain at most {_MAX_STATIONS} stations.")

    credentials: list[StationCredential] = []
    seen_station_ids: set[str] = set()
    for row in raw:
        if not isinstance(row, dict):
            raise ValueError("Each credential entry must be an object.")
        station_id = row.get("station_id")
        api_key = row.get("api_key")
        elevation_m = row.get("elevation_m", 0.0)
        if (
            not isinstance(station_id, str)
            or not station_id
            or not isinstance(api_key, str)
            or not api_key
            or isinstance(elevation_m, bool)
            or not isinstance(elevation_m, (int, float))
            or not math.isfinite(elevation_m)
            or not -500.0 <= elevation_m <= 9000.0
        ):
            raise ValueError("Each entry needs station_id, api_key, and a valid elevation_m.")
        if station_id in seen_station_ids:
            raise ValueError("Station IDs in the credential file must be unique.")
        seen_station_ids.add(station_id)
        credentials.append(StationCredential(station_id, api_key, float(elevation_m)))
    return credentials


def validate_target(base_url: str, *, allow_remote: bool) -> str:
    parsed = urlsplit(base_url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Base URL must be an HTTP(S) URL without credentials, query, or fragment.")
    if parsed.scheme != "https" and parsed.hostname not in _LOCAL_HOSTS:
        raise ValueError("Remote load-test targets must use HTTPS.")
    if parsed.hostname not in _LOCAL_HOSTS and not allow_remote:
        raise ValueError("Remote targets require --allow-remote and a dedicated test environment.")
    if not parsed.path.rstrip("/").endswith("/api/v1"):
        raise ValueError("Base URL must end in /api/v1.")
    return base_url.rstrip("/") + "/"


def _expected_station_pressure(elevation_m: float) -> float:
    clamped_elevation = max(-500.0, min(9000.0, elevation_m))
    return 1013.25 * math.pow(1.0 - 2.25577e-5 * clamped_elevation, 5.25588)


def _percentile_95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = math.ceil(0.95 * len(ordered)) - 1
    return ordered[index]


async def run_load_test(
    base_url: str,
    credentials: list[StationCredential],
    *,
    duration_seconds: float = 60.0,
    concurrency: int = 100,
    transport: httpx.AsyncBaseTransport | None = None,
) -> LoadSummary:
    if not credentials or len(credentials) > _MAX_STATIONS:
        raise ValueError(f"Provide between 1 and {_MAX_STATIONS} station credentials.")
    if duration_seconds < 0 or duration_seconds > 3600:
        raise ValueError("Duration must be between 0 and 3600 seconds.")
    if concurrency < 1 or concurrency > 1000:
        raise ValueError("Concurrency must be between 1 and 1000.")

    url = base_url.rstrip("/") + "/"
    semaphore = asyncio.Semaphore(concurrency)
    latencies_ms: list[float] = []
    status_counts: Counter[str] = Counter()
    request_error_counts: Counter[str] = Counter()
    start = time.perf_counter()
    limits = httpx.Limits(
        max_connections=concurrency,
        max_keepalive_connections=min(concurrency, 100),
    )

    async with httpx.AsyncClient(
        base_url=url,
        timeout=15.0,
        limits=limits,
        transport=transport,
    ) as client:

        async def send_one(index: int, station: StationCredential) -> None:
            scheduled_at = start + duration_seconds * index / len(credentials)
            await asyncio.sleep(max(0.0, scheduled_at - time.perf_counter()))
            timestamp = datetime.now(UTC).isoformat()
            payload = {
                "observations": [
                    {
                        "station_id": station.station_id,
                        "ts": timestamp,
                        "t_c": 24.0 + (index % 31) / 10.0,
                        "p_hpa": _expected_station_pressure(station.elevation_m)
                        + (index % 5) / 10.0,
                        "rh_pct": 55.0 + index % 20,
                        "pressure_type": "station",
                        "source": "phase8_load_test",
                        "simulated": True,
                    }
                ]
            }
            async with semaphore:
                request_start = time.perf_counter()
                try:
                    response = await client.post(
                        "observations",
                        json=payload,
                        headers={"X-API-Key": station.api_key},
                    )
                except httpx.RequestError as exc:
                    elapsed_ms = (time.perf_counter() - request_start) * 1000.0
                    latencies_ms.append(elapsed_ms)
                    request_error_counts[type(exc).__name__] += 1
                else:
                    elapsed_ms = (time.perf_counter() - request_start) * 1000.0
                    latencies_ms.append(elapsed_ms)
                    status_counts[str(response.status_code)] += 1

        await asyncio.gather(
            *(send_one(index, station) for index, station in enumerate(credentials))
        )

    elapsed_seconds = time.perf_counter() - start
    attempted = len(credentials)
    accepted = status_counts.get("202", 0)
    failed = attempted - accepted
    p95_latency_ms = _percentile_95(latencies_ms)
    return LoadSummary(
        simulated=True,
        target_station_readings_per_minute=attempted,
        attempted_requests=attempted,
        accepted_requests=accepted,
        failed_requests=failed,
        elapsed_seconds=round(elapsed_seconds, 3),
        requests_per_second=round(accepted / elapsed_seconds, 2) if elapsed_seconds else 0.0,
        p95_latency_ms=round(p95_latency_ms, 2) if p95_latency_ms is not None else None,
        status_counts=dict(status_counts),
        request_error_counts=dict(request_error_counts),
    )


async def _run(args: argparse.Namespace) -> None:
    base_url = validate_target(args.base_url, allow_remote=args.allow_remote)
    credentials = load_credentials(args.credentials)
    station_count = len(credentials) if args.station_count is None else args.station_count
    if station_count < 1 or station_count > len(credentials):
        raise ValueError("Station count must be between 1 and the number of credentials provided.")
    summary = await run_load_test(
        base_url,
        credentials[:station_count],
        duration_seconds=args.duration_seconds,
        concurrency=args.concurrency,
    )
    print(json.dumps(asdict(summary), indent=2, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True, help="Local or dedicated test API base URL.")
    parser.add_argument(
        "--credentials",
        required=True,
        type=Path,
        help="Local JSON array of station_id, api_key, and optional elevation_m entries.",
    )
    parser.add_argument("--station-count", type=int)
    parser.add_argument("--duration-seconds", type=float, default=60.0)
    parser.add_argument("--concurrency", type=int, default=100)
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="Allow HTTPS non-local targets; use only a dedicated test environment.",
    )
    args = parser.parse_args()
    try:
        asyncio.run(_run(args))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
