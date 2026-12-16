from dataclasses import asdict

from psycopg import Connection
from psycopg.rows import class_row

from app.domain import Reservation

_INSERT_RESERVATION_IF_KEY_IS_FREE = """
    INSERT INTO reservations (id, idempotency_key, quota_id, quantity)
    VALUES (%(id)s, %(idempotency_key)s, %(quota_id)s, %(quantity)s)
    ON CONFLICT (idempotency_key) DO NOTHING
"""

_SELECT_RESERVATION_BY_KEY = """
    SELECT id, idempotency_key, quota_id, quantity
      FROM reservations
     WHERE idempotency_key = %(idempotency_key)s
"""

_TAKE_CAPACITY = """
    UPDATE quotas
       SET remaining = remaining - %(quantity)s
     WHERE id = %(quota_id)s
       AND remaining >= %(quantity)s
"""

_SELECT_QUOTA = "SELECT 1 FROM quotas WHERE id = %(quota_id)s"


class ReservationRepository:
    """SQL-запросы к резервам и квотам.

    Транзакцией управляет вызывающий код: репозиторий работает внутри
    переданного соединения.
    """

    def __init__(self, *, connection: Connection) -> None:
        self._connection = connection

    def add_if_key_is_free(self, *, reservation: Reservation) -> bool:
        """Сохраняет резерв. Возвращает False, если ключ уже занят.

        Если тот же ключ сейчас сохраняет другая транзакция, ждёт её завершения.
        """
        cursor = self._connection.execute(
            query=_INSERT_RESERVATION_IF_KEY_IS_FREE,
            params=asdict(reservation),
        )
        return cursor.rowcount == 1

    def get_by_idempotency_key(self, *, idempotency_key: str) -> Reservation | None:
        with self._connection.cursor(row_factory=class_row(Reservation)) as cursor:
            cursor.execute(
                query=_SELECT_RESERVATION_BY_KEY,
                params={"idempotency_key": idempotency_key},
            )
            return cursor.fetchone()

    def take_capacity(self, *, quota_id: str, quantity: int) -> bool:
        """Уменьшает остаток квоты, если его хватает.

        Возвращает False, если остатка не хватает или квоты нет. Конкурентные
        вызовы для одной квоты ждут друг друга, а условие проверяется на
        актуальном остатке.
        """
        cursor = self._connection.execute(
            query=_TAKE_CAPACITY,
            params={"quota_id": quota_id, "quantity": quantity},
        )
        return cursor.rowcount == 1

    def quota_exists(self, *, quota_id: str) -> bool:
        cursor = self._connection.execute(query=_SELECT_QUOTA, params={"quota_id": quota_id})
        return cursor.fetchone() is not None
