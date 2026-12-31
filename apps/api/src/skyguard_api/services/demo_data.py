"""Reproducible, explicitly simulated station data for product demonstrations."""

import math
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


@dataclass(frozen=True, slots=True)
class DemoStation:
    station: StationCreate
    scenario: str
    base_t_c: float
    base_p_hpa: float
    base_rh_pct: float
    phase: float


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
        27.0,
        990.0,
        56.0,
        0.1,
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
        29.0,
        992.0,
        52.0,
        0.3,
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
        30.0,
        970.0,
        43.0,
        0.5,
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
        1008.0,
        72.0,
        0.7,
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
        29.0,
        1004.0,
        68.0,
        0.9,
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
        16.0,
        780.0,
        61.0,
        1.1,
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
        26.0,
        950.0,
        58.0,
        1.3,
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
    age_hours: int,
) -> tuple[float, float, float]:
    hour = ts.hour
    daily = math.sin((2.0 * math.pi * (hour - 14) / 24.0) + station.phase)
    semidiurnal = math.cos((2.0 * math.pi * hour / 12.0) + station.phase)
    t_c = station.base_t_c + 4.0 * daily
    p_hpa = station.base_p_hpa + 1.5 * semidiurnal
    rh_pct = station.base_rh_pct - 3.0 * (t_c - station.base_t_c)
    rh_pct += 6.0 * math.sin((2.0 * math.pi * (hour + 3) / 24.0) + station.phase)

    front_weight = max(0.0, 1.0 - abs(age_hours - 24) / 10.0)
    t_c += 2.5 * front_weight
    p_hpa -= 2.0 * front_weight
    rh_pct += 12.0 * front_weight

    elapsed_hours = DEMO_WINDOW_HOURS - 1 - age_hours
    if station.scenario == "spike" and age_hours == 4:
        t_c += 14.0
    elif station.scenario == "drift":
        t_c += 0.18 * elapsed_hours / 24.0
    elif station.scenario == "step_bias" and age_hours <= 12:
        t_c += 3.0
    elif station.scenario == "noise_burst" and age_hours <= 12:
        t_c += 3.0 * math.sin(hour * 2.7 + station.phase)
        p_hpa += 2.0 * math.cos(hour * 2.1 + station.phase)
    elif station.scenario == "frozen" and age_hours <= 24:
        frozen_ts = ts + timedelta(hours=age_hours - 24)
        frozen_hour = frozen_ts.hour
        frozen_daily = math.sin(
            (2.0 * math.pi * (frozen_hour - 14) / 24.0) + station.phase
        )
        frozen_semidiurnal = math.cos(
            (2.0 * math.pi * frozen_hour / 12.0) + station.phase
        )
        frozen_age = 24
        frozen_front = max(0.0, 1.0 - abs(frozen_age - 24) / 10.0)
        t_c = station.base_t_c + 4.0 * frozen_daily + 2.5 * frozen_front
        p_hpa = station.base_p_hpa + 1.5 * frozen_semidiurnal - 2.0 * frozen_front
        rh_pct = station.base_rh_pct - 3.0 * (t_c - station.base_t_c)
        rh_pct += 6.0 * math.sin(
            (2.0 * math.pi * (frozen_hour + 3) / 24.0) + station.phase
        )
        rh_pct += 12.0 * frozen_front

    return round(t_c, 2), round(p_hpa, 2), round(min(98.0, max(20.0, rh_pct)), 2)


def build_demo_observations(
    now: datetime | None = None,
) -> tuple[list[ObservationIn], datetime, datetime]:
    """Build the same 72-hour, hourly simulated history for a given UTC hour."""
    end = _hour_floor(now or datetime.now(UTC))
    start = end - timedelta(hours=DEMO_WINDOW_HOURS - 1)
    observations: list[ObservationIn] = []

    for station in DEMO_STATIONS:
        for offset in range(DEMO_WINDOW_HOURS):
            ts = start + timedelta(hours=offset)
            age_hours = int((end - ts).total_seconds() // 3600)
            t_c, p_hpa, rh_pct = _base_reading(station, ts, age_hours)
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
