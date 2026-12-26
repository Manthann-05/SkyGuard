from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from skyguard_api.models import Station


class HealthRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def ping(self) -> bool:
        result = await self._session.execute(text("SELECT 1"))
        return result.scalar() == 1


class StationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_stations(self, limit: int = 100) -> list[Station]:
        stmt = select(Station).order_by(Station.id).limit(limit)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
