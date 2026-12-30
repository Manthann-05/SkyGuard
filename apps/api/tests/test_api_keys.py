from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from skyguard_api.config import Settings
from skyguard_api.models import ApiKey, Station
from skyguard_api.repositories.api_keys import ApiKeyRepository
from skyguard_api.repositories.telemetry import TelemetryRepository
from skyguard_api.services.api_keys import (
    ApiKeyService,
    InvalidApiKeyError,
    hash_station_key,
)


def test_production_settings_require_a_non_placeholder_pepper() -> None:
    with pytest.raises(ValidationError, match="API_KEY_PEPPER"):
        Settings(app_env="production")

    settings = Settings(app_env="production", api_key_pepper="r" * 32, admin_api_key="a" * 32)
    assert settings.api_key_pepper == "r" * 32


class _MemoryApiKeyRepository(ApiKeyRepository):
    def __init__(self) -> None:
        self.api_key: ApiKey | None = None

    async def get_active_by_hash(self, key_hash: str) -> ApiKey | None:
        if self.api_key is None or not self.api_key.is_active or self.api_key.key_hash != key_hash:
            return None
        return self.api_key

    async def create_station_key(self, *, name: str, key_hash: str, station_id: str) -> ApiKey:
        self.api_key = ApiKey(
            id=uuid4(),
            name=name,
            key_hash=key_hash,
            role="ingest",
            station_id=station_id,
            is_active=True,
        )
        return self.api_key

    async def commit(self) -> None:
        return None

    async def revoke(self, key_id: UUID) -> str | None:
        if (
            self.api_key is None
            or self.api_key.id != key_id
            or not self.api_key.is_active
        ):
            return None
        self.api_key.is_active = False
        return self.api_key.station_id


class _MemoryTelemetryRepository(TelemetryRepository):
    def __init__(self) -> None:
        self.station = Station(
            id="IND-DEL-SAFD",
            name="Safdarjung",
            lat=28.5844,
            lon=77.2058,
            elevation_m=216.0,
            cadence_s=3600,
            pressure_type="station",
        )

    async def get_station(self, station_id: str) -> Station | None:
        return self.station if station_id == self.station.id else None


@pytest.mark.asyncio
async def test_provisioned_key_is_hashed_and_station_scoped() -> None:
    key_repository = _MemoryApiKeyRepository()
    service = ApiKeyService(
        key_repository,
        _MemoryTelemetryRepository(),
        pepper="test-only-pepper",
    )

    issued = await service.provision_station_key(station_id="IND-DEL-SAFD", name="Field unit")

    assert issued.secret.startswith("sg_live_")
    assert key_repository.api_key is not None
    assert key_repository.api_key.key_hash == hash_station_key(issued.secret, "test-only-pepper")
    assert key_repository.api_key.key_hash != issued.secret
    identity = await service.authenticate_ingest_key(issued.secret)
    assert identity.station_id == "IND-DEL-SAFD"
    assert identity.key_id == issued.key_id

    with pytest.raises(InvalidApiKeyError):
        await service.authenticate_ingest_key("sg_live_invalid")

    assert await service.revoke_key(issued.key_id) == "IND-DEL-SAFD"
    with pytest.raises(InvalidApiKeyError):
        await service.authenticate_ingest_key(issued.secret)
    assert await service.revoke_key(issued.key_id) is None


@pytest.mark.asyncio
async def test_provisioning_rejects_unknown_station() -> None:
    service = ApiKeyService(
        _MemoryApiKeyRepository(),
        _MemoryTelemetryRepository(),
        pepper="test-only-pepper",
    )

    with pytest.raises(LookupError, match="Station 'IND-NOPE-00' not found"):
        await service.provision_station_key(station_id="IND-NOPE-00", name="Field unit")
