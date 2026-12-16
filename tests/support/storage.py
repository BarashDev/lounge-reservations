import psycopg

DEFAULT_QUOTA_ID = "LOUNGE-DAY-1"
# По контракту в чистом хранилище у квоты остаток 5.
INITIAL_REMAINING = 5


class Storage:
    """Прямой доступ к базе: подготовка состояния и проверки в тестах."""

    def __init__(self, *, database_url: str) -> None:
        self._database_url = database_url

    def wipe(self) -> None:
        """Пустая база: ни таблиц, ни истории миграций."""
        self._execute(query="DROP SCHEMA public CASCADE")
        self._execute(query="CREATE SCHEMA public")

    def reset(self) -> None:
        """Состояние чистого хранилища без перезапуска сервиса."""
        self._execute(query="TRUNCATE reservations")
        self._execute(
            query="UPDATE quotas SET remaining = %(remaining)s WHERE id = %(id)s",
            params={"id": DEFAULT_QUOTA_ID, "remaining": INITIAL_REMAINING},
        )

    def remaining(self, *, quota_id: str = DEFAULT_QUOTA_ID) -> int:
        return self._fetch_value(
            query="SELECT remaining FROM quotas WHERE id = %(id)s",
            params={"id": quota_id},
        )

    def reservations_count(self) -> int:
        return self._fetch_value(query="SELECT count(*) FROM reservations")

    def reserved_quantity(self) -> int:
        return self._fetch_value(query="SELECT coalesce(sum(quantity), 0) FROM reservations")

    def _execute(self, *, query: str, params: dict | None = None) -> None:
        with psycopg.connect(conninfo=self._database_url, autocommit=True) as connection:
            connection.execute(query=query, params=params)

    def _fetch_value(self, *, query: str, params: dict | None = None):
        with psycopg.connect(conninfo=self._database_url, autocommit=True) as connection:
            return connection.execute(query=query, params=params).fetchone()[0]
