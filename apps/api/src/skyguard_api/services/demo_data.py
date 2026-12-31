"""Reproducible, explicitly simulated station data for product demonstrations."""

import math
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from skyguard_api.config import Settings
from skyguard_api.repositories.telemetry import TelemetryRepository
from skyguard_api.schemas.common import PressureType
from skyguard_api.schemas.telemetry import (
    DemoSeedResponse,
    ObservationIn,
    StationCreate,
)
from skyguard_api.services.telemetry import StreamPublisher, TelemetryService

DEMO_DATASET = "skyguard-simulated-demo-v1"
DEMO_SOURCE = "skyguard_demo"
DEMO_WINDOW_HOURS = 72
DEMO_DRIFT_T_C_PER_DAY = 0.9


@dataclass(frozen=True, slots=True)
class DemoStation:
    station: StationCreate
    scenario: str
    mean_t_c: float
    annual_t_amplitude: float
    diurnal_t_amplitude: float
    base_rh_pct: float
    rh_annual_amplitude: float
    is_hills: bool = False


DEMO_STATIONS = (
    DemoStation(
        StationCreate(
            id="SIM-DELHI-BASE",
            name="Simulated Delhi AWS - Baseline",
            lat=28.6139,
            lon=77.2090,
            elevation_m=216.0,
            region="North India",
            simulated=True,
        ),
        "baseline",
        25.5,
        10.5,
        6.2,
        58.0,
        22.0,
    ),
    DemoStation(
        StationCreate(
            id="SIM-AGRA-SPIKE",
            name="Simulated Agra AWS - Spike",
            lat=27.1767,
            lon=78.0081,
            elevation_m=171.0,
            region="North India",
            simulated=True,
        ),
        "spike",
        25.5,
        10.5,
        6.2,
        58.0,
        22.0,
    ),
    DemoStation(
        StationCreate(
            id="SIM-JAIPUR-FROZEN",
            name="Simulated Jaipur AWS - Frozen Sensor",
            lat=26.9124,
            lon=75.7873,
            elevation_m=431.0,
            region="Northwest India",
            simulated=True,
        ),
        "frozen",
        27.5,
        12.0,
        8.2,
        38.0,
        19.0,
    ),
    DemoStation(
        StationCreate(
            id="SIM-MUMBAI-DRIFT",
            name="Simulated Mumbai AWS - Gradual Drift",
            lat=19.0760,
            lon=72.8777,
            elevation_m=14.0,
            region="West India",
            simulated=True,
        ),
        "drift",
        28.0,
        3.2,
        3.0,
        77.0,
        14.0,
    ),
    DemoStation(
        StationCreate(
            id="SIM-HOOGLY-BASE",
            name="Simulated Hooghly AWS - Baseline",
            lat=22.9000,
            lon=88.4000,
            elevation_m=20.0,
            region="East India",
            simulated=True,
        ),
        "baseline",
        25.5,
        10.5,
        6.2,
        58.0,
        22.0,
    ),
    DemoStation(
        StationCreate(
            id="SIM-KOLKATA-STEP",
            name="Simulated Kolkata AWS - Step Bias",
            lat=22.5726,
            lon=88.3639,
            elevation_m=9.0,
            region="East India",
            simulated=True,
        ),
        "step_bias",
        25.5,
        10.5,
        6.2,
        58.0,
        22.0,
    ),
    DemoStation(
        StationCreate(
            id="SIM-SHIMLA-NOISE",
            name="Simulated Shimla AWS - Noise Burst",
            lat=31.1048,
            lon=77.1734,
            elevation_m=2276.0,
            region="Himalayas",
            simulated=True,
        ),
        "noise_burst",
        15.5,
        8.5,
        5.0,
        68.0,
        18.0,
        True,
    ),
    DemoStation(
        StationCreate(
            id="SIM-PUNE-COASTAL",
            name="Simulated Pune AWS - Baseline",
            lat=18.5204,
            lon=73.8567,
            elevation_m=560.0,
            region="West India",
            simulated=True,
        ),
        "baseline",
        25.5,
        10.5,
        6.2,
        58.0,
        22.0,
    ),
)


class DemoDataConflictError(Exception):
    """Raised when demo station IDs conflict with non-demo data."""


class DemoDataDisabledError(Exception):
    """Raised when demo seeding is not explicitly enabled."""


def _hour_floor(value: datetime) -> datetime:
    normalized = value.astimezone(UTC)
    return normalized.replace(minute=0, second=0, microsecond=0)


def _base_reading(
    station: DemoStation,
    ts: datetime,
    shared_t: float,
    shared_p: float,
    local_t_noise: float,
    local_p_noise: float,
    local_rh_noise: float,
) -> tuple[float, float, float]:
    doy = ts.timetuple().tm_yday
    local_hour = ts.hour + station.station.lon / 15.0
    elev_adj = (
        -0.002 * max(0.0, station.station.elevation_m - 200.0) if not station.is_hills else 0.0
    )
    t_annual = station.annual_t_amplitude * math.sin(2.0 * math.pi * (doy - 60.0) / 365.25)
    t_diurnal = station.diurnal_t_amplitude * math.sin(2.0 * math.pi * (local_hour - 8.5) / 24.0)
    t_c = station.mean_t_c + elev_adj + t_annual + t_diurnal + shared_t + local_t_noise

    elevation = max(-500.0, min(9000.0, station.station.elevation_m))
    base_p = 1013.25 * ((1.0 - 2.25577e-5 * elevation) ** 5.25588)
    p_annual = -5.5 * math.sin(2.0 * math.pi * (doy - 70.0) / 365.25)
    p_tide_12h = 1.6 * math.cos(2.0 * math.pi * (local_hour - 10.0) / 12.0)
    p_diurnal_24h = 0.8 * math.cos(2.0 * math.pi * (local_hour - 9.0) / 24.0)
    p_hpa = base_p + p_annual + p_tide_12h + p_diurnal_24h + shared_p + local_p_noise

    rh_annual = station.rh_annual_amplitude * math.sin(2.0 * math.pi * (doy - 120.0) / 365.25)
    rh_pct = station.base_rh_pct + rh_annual - 2.2 * t_diurnal + local_rh_noise

    rh_pct = min(100.0, max(5.0, rh_pct))
    return (
        round(t_c / 0.1) * 0.1,
        round(p_hpa / 0.1) * 0.1,
        round(rh_pct / 0.5) * 0.5,
    )


def build_demo_observations(
    now: datetime | None = None,
) -> tuple[list[ObservationIn], datetime, datetime]:
    """Build the same 72-hour, hourly simulated history for a given UTC hour."""
    end = _hour_floor(now or datetime.now(UTC))
    start = end - timedelta(hours=DEMO_WINDOW_HOURS - 1)
    observations: list[ObservationIn] = []
    rng = random.Random(2026073)
    shared_p = [0.0] * DEMO_WINDOW_HOURS
    shared_t = [0.0] * DEMO_WINDOW_HOURS
    p_noise = [rng.gauss(0.0, 0.28) for _ in range(DEMO_WINDOW_HOURS)]
    t_noise = [rng.gauss(0.0, 0.14) for _ in range(DEMO_WINDOW_HOURS)]
    for offset in range(1, DEMO_WINDOW_HOURS):
        shared_p[offset] = 0.985 * shared_p[offset - 1] + p_noise[offset]
        shared_t[offset] = 0.98 * shared_t[offset - 1] + t_noise[offset]

    for station in DEMO_STATIONS:
        local_t_noise = [rng.gauss(0.0, 0.35) for _ in range(DEMO_WINDOW_HOURS)]
        local_p_noise = [rng.gauss(0.0, 0.22) for _ in range(DEMO_WINDOW_HOURS)]
        local_rh_noise = [rng.gauss(0.0, 1.8) for _ in range(DEMO_WINDOW_HOURS)]
        baseline = [
            _base_reading(
                station,
                start + timedelta(hours=offset),
                shared_t[offset],
                shared_p[offset],
                local_t_noise[offset],
                local_p_noise[offset],
                local_rh_noise[offset],
            )
            for offset in range(DEMO_WINDOW_HOURS)
        ]
        frozen_reading = baseline[DEMO_WINDOW_HOURS - 1 - 24]

        for offset in range(DEMO_WINDOW_HOURS):
            ts = start + timedelta(hours=offset)
            age_hours = DEMO_WINDOW_HOURS - 1 - offset
            elapsed_hours = DEMO_WINDOW_HOURS - 1 - age_hours
            t_c, p_hpa, rh_pct = baseline[offset]
            if station.scenario == "spike" and age_hours == 4:
                t_c += 14.0
            elif station.scenario == "drift":
                t_c += DEMO_DRIFT_T_C_PER_DAY * elapsed_hours / 24.0
            elif station.scenario == "step_bias" and age_hours <= 24:
                t_c += 3.0
            elif station.scenario == "noise_burst" and age_hours <= 24:
                burst_start = DEMO_WINDOW_HOURS - 1 - 24
                burst_envelope = min(1.0, (offset - burst_start + 1) / 3.0)
                burst_sign = -1.0 if elapsed_hours % 2 else 1.0
                t_c += 1.5 * burst_sign * burst_envelope
                p_hpa += 0.6 * burst_sign * burst_envelope
            elif station.scenario == "frozen" and age_hours <= 24:
                t_c, p_hpa, rh_pct = frozen_reading
            observations.append(
                ObservationIn(
                    station_id=station.station.id,
                    ts=ts,
                    t_c=t_c,
                    p_hpa=p_hpa,
                    rh_pct=rh_pct,
                    pressure_type=PressureType.STATION,
                    source=DEMO_SOURCE,
                    simulated=True,
                )
            )

    return observations, start, end


class DemoDataService:
    def __init__(
        self,
        repository: TelemetryRepository,
        publisher: StreamPublisher,
        settings: Settings,
    ) -> None:
        self._repository = repository
        self._telemetry = TelemetryService(repository, publisher=publisher)
        self._settings = settings

    async def seed(self, now: datetime | None = None) -> DemoSeedResponse:
        if not self._settings.demo_data_enabled:
            raise DemoDataDisabledError

        for demo_station in DEMO_STATIONS:
            existing = await self._repository.get_station(demo_station.station.id)
            if existing is not None and not existing.simulated:
                raise DemoDataConflictError(
                    f"Station ID '{demo_station.station.id}' is already used by non-simulated data."
                )
            await self._telemetry.register_station(demo_station.station)

        generated, start, end = build_demo_observations(now)
        latest_by_station, _ = await self._repository.get_observation_ingest_state(generated)
        if latest_by_station:
            generated, start, end = build_demo_observations(max(latest_by_station.values()))
        latest_by_station, existing_keys = await self._repository.get_observation_ingest_state(
            generated
        )
        fresh = [
            item
            for item in generated
            if (item.station_id, item.ts) not in existing_keys
            and (
                item.station_id not in latest_by_station
                or item.ts > latest_by_station[item.station_id]
            )
        ]
        missing_before_latest = [
            item
            for item in generated
            if (item.station_id, item.ts) not in existing_keys
            and item.station_id in latest_by_station
            and item.ts <= latest_by_station[item.station_id]
        ]
        if missing_before_latest:
            raise DemoDataConflictError(
                "The simulated history has an incomplete timestamp range; refusing to "
                "quarantine its missing historical readings as out-of-order."
            )

        accepted_count = 0
        queued_count = 0
        if fresh:
            result = await self._telemetry.ingest_observations(fresh)
            if result.quarantined_count:
                raise RuntimeError(
                    "The demo seed encountered quarantined observations; "
                    "check the API and database logs."
                )
            accepted_count = result.accepted_count
            queued_count = result.queued_count

        return DemoSeedResponse(
            dataset=DEMO_DATASET,
            simulated=True,
            station_count=len(DEMO_STATIONS),
            generated_observation_count=len(generated),
            accepted_observation_count=accepted_count,
            queued_observation_count=queued_count,
            window_start=start,
            window_end=end,
        )
