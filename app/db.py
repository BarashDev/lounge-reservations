"""Схема хранилища и начальные данные.

Схема создаётся при старте сервиса идемпотентно: повторный запуск на том же
хранилище ничего не пересоздаёт и не сбрасывает остаток квоты.
"""

from psycopg_pool import ConnectionPool

# Квоты, которые должны существовать в чистом хранилище.
SEED_QUOTAS: dict[str, int] = {"LOUNGE-DAY-1": 5}

# Произвольный идентификатор advisory-блокировки: несколько процессов сервиса,
# стартующих одновременно, инициализируют схему по очереди.
_INIT_LOCK_ID = 7_340_001

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS quotas (
    id        TEXT PRIMARY KEY,
    remaining INTEGER NOT NULL CHECK (remaining >= 0)
);

CREATE TABLE IF NOT EXISTS reservations (
    id              UUID PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    -- Проверка внешнего ключа откладывается до COMMIT: резерв вставляется
    -- раньше, чем проверяется квота (см. app/service.py), а при неизвестной
    -- квоте транзакция откатывается и до COMMIT не доходит.
    quota_id        TEXT NOT NULL REFERENCES quotas (id) DEFERRABLE INITIALLY DEFERRED,
    quantity        INTEGER NOT NULL CHECK (quantity > 0),
    -- Тело успешного ответа хранится как есть, чтобы повтор вернул те же байты.
    response_body   TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def init_db(pool: ConnectionPool) -> None:
    with pool.connection() as conn:  # одна транзакция, COMMIT при выходе
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_INIT_LOCK_ID,))
        conn.execute(SCHEMA_SQL)
        for quota_id, remaining in SEED_QUOTAS.items():
            conn.execute(
                "INSERT INTO quotas (id, remaining) VALUES (%s, %s) "
                "ON CONFLICT (id) DO NOTHING",
                (quota_id, remaining),
            )
