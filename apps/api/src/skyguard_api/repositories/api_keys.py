"""Database access for station-scoped API keys."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from skyguard_api.models import ApiKey, AuditLog


class ApiKeyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_active_by_hash(self, key_hash: str) -> ApiKey | None:
        statement = select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.is_active.is_(True))
        return (await self._session.execute(statement)).scalar_one_or_none()

    async def create_station_key(self, *, name: str, key_hash: str, station_id: str) -> ApiKey:
        api_key = ApiKey(
            name=name,
            key_hash=key_hash,
            role="ingest",
            station_id=station_id,
            is_active=True,
        )
        self._session.add(api_key)
        await self._session.flush()
        self._session.add(
            AuditLog(
                actor="local-cli",
                action="API_KEY_PROVISIONED",
                target=station_id,
                details={"api_key_id": str(api_key.id), "name": name},
            )
        )
        return api_key

    async def revoke(self, key_id: UUID) -> str | None:
        api_key = await self._session.get(ApiKey, key_id)
        if api_key is None or not api_key.is_active:
            return None
        api_key.is_active = False
        station_id = api_key.station_id or str(api_key.id)
        self._session.add(
            AuditLog(
                actor="local-cli",
                action="API_KEY_REVOKED",
                target=station_id,
                details={"api_key_id": str(api_key.id)},
            )
        )
        await self._session.commit()
        return station_id

    async def commit(self) -> None:
        await self._session.commit()
