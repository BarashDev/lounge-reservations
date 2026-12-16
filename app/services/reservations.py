from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import Reservation
from app.db.repository import ReservationRepository
from app.services.errors import (
    IdempotencyConflict,
    InsufficientCapacity,
    ReservationError,
    UnknownQuota,
)


class ReservationService:
    def __init__(self, *, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def reserve(self, *, idempotency_key: str, quota_id: str, quantity: int) -> Reservation:
        """Создаёт резерв или возвращает созданный ранее по тому же ключу.

        Всё происходит в одной транзакции: сначала занимаем ключ, потом
        списываем остаток. Выход из `session.begin()` без исключения — COMMIT,
        с исключением — ROLLBACK. Почему шаги идут именно в таком порядке,
        описано в README.
        """
        async with self._session_factory() as session, session.begin():
            repository = ReservationRepository(session=session)

            reservation, created = await repository.get_or_create(
                idempotency_key=idempotency_key,
                quota_id=quota_id,
                quantity=quantity,
            )
            if not created:
                if not reservation.matches(quota_id=quota_id, quantity=quantity):
                    raise IdempotencyConflict()
                return reservation

            if not await repository.take_capacity(quota_id=quota_id, quantity=quantity):
                raise await self._capacity_error(repository=repository, quota_id=quota_id)

            return reservation

    @staticmethod
    async def _capacity_error(
        *, repository: ReservationRepository, quota_id: str
    ) -> ReservationError:
        if await repository.quota_exists(quota_id=quota_id):
            return InsufficientCapacity()
        return UnknownQuota()
