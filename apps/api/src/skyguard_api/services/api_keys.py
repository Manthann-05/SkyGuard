"""Station-scoped API key provisioning and authentication."""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from uuid import UUID

from skyguard_api.repositories.api_keys import ApiKeyRepository
from skyguard_api.repositories.telemetry import TelemetryRepository


class InvalidApiKeyError(Exception):
    """Raised when a credential is not an active station ingest key."""


@dataclass(frozen=True, slots=True)
class IngestKeyIdentity:
    key_id: UUID
    station_id: str


@dataclass(frozen=True, slots=True)
class IssuedStationKey:
    key_id: UUID
    station_id: str
    secret: str


def hash_station_key(secret: str, pepper: str) -> str:
    return hmac.new(pepper.encode("utf-8"), secret.encode("utf-8"), hashlib.sha256).hexdigest()


class ApiKeyService:
    def __init__(
        self,
        repository: ApiKeyRepository,
        telemetry_repository: TelemetryRepository,
        pepper: str,
    ) -> None:
        self._repository = repository
        self._telemetry_repository = telemetry_repository
        self._pepper = pepper

    async def provision_station_key(self, *, station_id: str, name: str) -> IssuedStationKey:
        normalized_name = name.strip()
        if not normalized_name:
            raise ValueError("API key name must not be empty.")
        station = await self._telemetry_repository.get_station(station_id)
        if station is None:
            raise LookupError(f"Station '{station_id}' not found.")

        secret = f"sg_live_{secrets.token_urlsafe(32)}"
        api_key = await self._repository.create_station_key(
            name=normalized_name,
            key_hash=hash_station_key(secret, self._pepper),
            station_id=station_id,
        )
        await self._repository.commit()
        if api_key.id is None:
            raise RuntimeError("The database did not assign an API key ID.")
        return IssuedStationKey(key_id=api_key.id, station_id=station_id, secret=secret)

    async def authenticate_ingest_key(self, secret: str) -> IngestKeyIdentity:
        api_key = await self._repository.get_active_by_hash(hash_station_key(secret, self._pepper))
        if (
            api_key is None
            or api_key.role != "ingest"
            or api_key.station_id is None
            or api_key.id is None
        ):
            raise InvalidApiKeyError
        return IngestKeyIdentity(key_id=api_key.id, station_id=api_key.station_id)

    async def revoke_key(self, key_id: UUID) -> str | None:
        return await self._repository.revoke(key_id)
