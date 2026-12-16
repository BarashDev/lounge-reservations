from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Quota, Reservation


class ReservationRepository:
    """Запросы к резервам и квотам.

    Транзакцией управляет вызывающий код: репозиторий работает внутри
    переданной сессии.
    """

    def __init__(self, *, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create(
        self, *, idempotency_key: str, quota_id: str, quantity: int
    ) -> tuple[Reservation, bool]:
        """Создаёт резерв с ключом или возвращает уже сохранённый по этому ключу.

        Возвращает пару (резерв, создан ли он сейчас). Если тот же ключ в этот
        момент сохраняет другая транзакция, ждёт её завершения.
        """
        insert_statement = (
            insert(Reservation)
            .values(
                id=uuid4(),
                idempotency_key=idempotency_key,
                quota_id=quota_id,
                quantity=quantity,
            )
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

    async def take_capacity(self, *, quota_id: str, quantity: int) -> bool:
        """Уменьшает остаток квоты, если его хватает.

        Возвращает False, если остатка не хватает или квоты нет. Проверка и
        списание — один UPDATE, поэтому конкурентные вызовы не продадут
        больше остатка.
        """
        statement = (
            update(Quota)
            .where(Quota.id == quota_id, Quota.remaining >= quantity)
            .values(remaining=Quota.remaining - quantity)
            .returning(Quota.id)
        )
        updated_quota_id = await self._session.scalar(statement)
        return updated_quota_id is not None

    async def quota_exists(self, *, quota_id: str) -> bool:
        quota = await self._session.get(entity=Quota, ident=quota_id)
        return quota is not None
