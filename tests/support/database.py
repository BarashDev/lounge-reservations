import os
import subprocess
import sys
from dataclasses import dataclass

from sqlalchemy import URL, make_url

from app.settings import DEFAULT_DATABASE_URL
from tests.support.server import PROJECT_ROOT

TEST_DATABASE_NAME = "lounge_test"


@dataclass(frozen=True)
class DatabaseUrls:
    """Адреса одной базы в двух форматах.

    app_url — для сервиса и Alembic (SQLAlchemy + asyncpg),
    direct_url — для psycopg, через который тесты смотрят в базу напрямую.
    """

    app_url: str
    direct_url: str


def server_url() -> URL:
    """Сервер PostgreSQL для тестов: тот же, что в docker-compose.yml, если не задан другой."""
    return make_url(os.environ.get("TEST_DATABASE_URL", DEFAULT_DATABASE_URL))


def direct_url(*, url: URL) -> str:
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


def database_urls() -> DatabaseUrls:
    url = server_url().set(database=TEST_DATABASE_NAME)
    return DatabaseUrls(
        app_url=url.render_as_string(hide_password=False),
        direct_url=direct_url(url=url),
    )


def apply_migrations(*, database: DatabaseUrls) -> None:
    subprocess.run(
        args=[sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=PROJECT_ROOT,
        env={**os.environ, "DATABASE_URL": database.app_url},
        check=True,
        capture_output=True,
    )
