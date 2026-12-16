from pathlib import Path

from psycopg_pool import ConnectionPool

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

INITIAL_QUOTAS: dict[str, int] = {"LOUNGE-DAY-1": 5}

# Не даёт нескольким процессам сервиса создавать схему одновременно.
_MIGRATION_LOCK_ID = 7_340_001

_INSERT_QUOTA_IF_MISSING = """
    INSERT INTO quotas (id, remaining)
    VALUES (%(id)s, %(remaining)s)
    ON CONFLICT (id) DO NOTHING
"""


def apply_migrations(*, pool: ConnectionPool) -> None:
    """Создаёт таблицы и стартовые квоты, если их ещё нет.

    Повторный запуск на том же хранилище ничего не меняет, в том числе не
    сбрасывает остаток квоты.
    """
    with pool.connection() as connection:
        connection.execute(
            query="SELECT pg_advisory_xact_lock(%(lock_id)s)",
            params={"lock_id": _MIGRATION_LOCK_ID},
        )
        connection.execute(query=SCHEMA_PATH.read_text(encoding="utf-8"))
        for quota_id, remaining in INITIAL_QUOTAS.items():
            connection.execute(
                query=_INSERT_QUOTA_IF_MISSING,
                params={"id": quota_id, "remaining": remaining},
            )
