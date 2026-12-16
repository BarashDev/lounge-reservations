"""Резервирование: одна транзакция PostgreSQL на запрос.

Порядок шагов внутри транзакции важен:

1. Сначала занимается ключ идемпотентности: вставка резерва с
   ON CONFLICT (idempotency_key) DO NOTHING. Если такой же ключ сейчас вставляет
   другая транзакция, PostgreSQL заставляет эту ждать её завершения на
   уникальном индексе. Поэтому два одновременных запроса с одним ключом
   выстраиваются в очередь, и второй видит результат первого.
2. Затем условно списывается остаток:
   UPDATE ... SET remaining = remaining - q WHERE remaining >= q.
   Конкурирующие UPDATE одной строки ждут друг друга, и после ожидания условие
   проверяется заново на свежем значении строки, поэтому остаток не уходит в
   минус и не списывается дважды.
3. COMMIT фиксирует остаток, резерв и ключ вместе. При любом отказе
   выполняется ROLLBACK, и в хранилище не остаётся ничего.

Если поменять шаги 1 и 2 местами, второй запрос с тем же ключом ждал бы на
строке квоты, после ожидания увидел бы остаток 2 и ответил бы 409
insufficient_capacity вместо повтора исходного 201.
"""

import json
import uuid
from dataclasses import dataclass

from psycopg_pool import ConnectionPool

from app.validation import ReservationRequest


@dataclass
class ReservationError(Exception):
    status: int
    code: str
    message: str


def _response_body(reservation_id: uuid.UUID, request: ReservationRequest) -> str:
    return json.dumps(
        {
            "reservation_id": str(reservation_id),
            "quota_id": request.quota_id,
            "quantity": request.quantity,
        },
        ensure_ascii=False,
    )


def reserve(pool: ConnectionPool, request: ReservationRequest) -> str:
    """Создаёт резерв или повторяет ранее данный ответ.

    Возвращает JSON-тело ответа 201. При отказе выбрасывает ReservationError.
    """
    reservation_id = uuid.uuid4()
    body = _response_body(reservation_id, request)

    # Выход из блока без исключения — COMMIT, исключение — ROLLBACK.
    with pool.connection() as conn:
        inserted = conn.execute(
            """
            INSERT INTO reservations (id, idempotency_key, quota_id, quantity, response_body)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING id
            """,
            (reservation_id, request.idempotency_key, request.quota_id,
             request.quantity, body),
        ).fetchone()

        if inserted is None:
            # Ключ уже закреплён завершённой успешной транзакцией. При READ
            # COMMITTED этот запрос получает новый снимок и видит её строку.
            existing = conn.execute(
                "SELECT quota_id, quantity, response_body FROM reservations "
                "WHERE idempotency_key = %s",
                (request.idempotency_key,),
            ).fetchone()
            if existing is None:  # резервы не удаляются, сюда попасть нельзя
                raise RuntimeError("idempotency key conflict without a stored reservation")
            stored_quota_id, stored_quantity, stored_body = existing
            if (stored_quota_id, stored_quantity) != (request.quota_id, request.quantity):
                raise ReservationError(
                    409, "idempotency_conflict",
                    "Idempotency-Key was already used with different parameters",
                )
            return stored_body

        updated = conn.execute(
            """
            UPDATE quotas
               SET remaining = remaining - %s
             WHERE id = %s AND remaining >= %s
            RETURNING remaining
            """,
            (request.quantity, request.quota_id, request.quantity),
        ).fetchone()

        if updated is None:
            quota_exists = conn.execute(
                "SELECT 1 FROM quotas WHERE id = %s", (request.quota_id,)
            ).fetchone()
            if quota_exists is None:
                raise ReservationError(404, "unknown_quota", "quota not found")
            raise ReservationError(
                409, "insufficient_capacity", "not enough remaining capacity in quota"
            )

        return body
