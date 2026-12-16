import psycopg

QUOTA_ID = "LOUNGE-DAY-1"
INITIAL_REMAINING = 5


class Storage:
    """Прямой доступ к базе для подготовки состояния и проверок."""

    def __init__(self, *, database_url: str) -> None:
        self._database_url = database_url

    def wipe(self) -> None:
        self._execute(query="DROP SCHEMA public CASCADE")
        self._execute(query="CREATE SCHEMA public")

    def reset(self) -> None:
        """Состояние чистого хранилища без перезапуска сервиса."""
        self._execute(query="TRUNCATE reservations")
        self._execute(
            query="UPDATE quotas SET remaining = %(remaining)s WHERE id = %(id)s",
            params={"id": QUOTA_ID, "remaining": INITIAL_REMAINING},
        )

    def remaining(self) -> int:
        return self._fetch_value(
            query="SELECT remaining FROM quotas WHERE id = %(id)s",
            params={"id": QUOTA_ID},
        )

    def reservations_count(self) -> int:
        return self._fetch_value(query="SELECT count(*) FROM reservations")

    def _execute(self, *, query: str, params: dict | None = None) -> None:
        with psycopg.connect(conninfo=self._database_url, autocommit=True) as connection:
            connection.execute(query=query, params=params)

    def _fetch_value(self, *, query: str, params: dict | None = None) -> int:
        with psycopg.connect(conninfo=self._database_url, autocommit=True) as connection:
            return connection.execute(query=query, params=params).fetchone()[0]
