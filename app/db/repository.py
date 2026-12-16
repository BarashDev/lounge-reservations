from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Quota, Reservation


class ReservationRepository:
    """Запросы к резервам и квотам внутри транзакции вызывающего кода."""

    def __init__(self, *, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create(
        self, *, idempotency_key: str, quota_id: str, quantity: int
    ) -> tuple[Reservation, bool]:
        """Возвращает (резерв, создан ли он сейчас).

        Конкурентная вставка того же ключа ждёт завершения первой транзакции.
        """
        insert_statement = (
            insert(Reservation)
            .values(idempotency_key=idempotency_key, quota_id=quota_id, quantity=quantity)
            .on_conflict_do_nothing(index_elements=[Reservation.idempotency_key])
            .returning(Reservation)
        )
        created = await self._session.scalar(insert_statement)
        if created is not None:
            return created, True

        select_statement = select(Reservation).where(
            Reservation.idempotency_key == idempotency_key
        )
        existing = (await self._session.scalars(select_statement)).one()
        return existing, False

    async def quota_exists(self, *, quota_id: str) -> bool:
        return await self._session.get(entity=Quota, ident=quota_id) is not None

    async def take_capacity(self, *, quota_id: str, quantity: int) -> bool:
        """Списывает остаток одним UPDATE, если его хватает."""
        statement = (
            update(Quota)
            .where(Quota.id == quota_id, Quota.remaining >= quantity)
            .values(remaining=Quota.remaining - quantity)
            .returning(Quota.id)
        )
        return await self._session.scalar(statement) is not None
