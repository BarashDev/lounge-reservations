import os
import subprocess
import sys

import psycopg
from psycopg import sql
from sqlalchemy import URL, make_url

from app.settings import DEFAULT_DATABASE_URL
from tests.support.server import PROJECT_ROOT

TEST_DATABASE_NAME = "lounge_test"

_SERVER_URL = make_url(os.environ.get("TEST_DATABASE_URL", DEFAULT_DATABASE_URL))
_TEST_DATABASE_URL = _SERVER_URL.set(database=TEST_DATABASE_NAME)


def _psycopg_url(*, url: URL) -> str:
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


# Сервис и Alembic подключаются через asyncpg, тесты смотрят в базу через psycopg.
APP_DATABASE_URL = _TEST_DATABASE_URL.render_as_string(hide_password=False)
DIRECT_DATABASE_URL = _psycopg_url(url=_TEST_DATABASE_URL)


def recreate_test_database() -> None:
    drop_test_database()
    _execute_on_server(query=sql.SQL("CREATE DATABASE {}"))


def drop_test_database() -> None:
    _execute_on_server(query=sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)"))


def apply_migrations() -> None:
    subprocess.run(
        args=[sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=PROJECT_ROOT,
        env={**os.environ, "DATABASE_URL": APP_DATABASE_URL},
        check=True,
        capture_output=True,
    )


def _execute_on_server(*, query: sql.SQL) -> None:
    with psycopg.connect(
        conninfo=_psycopg_url(url=_SERVER_URL), autocommit=True, connect_timeout=5
    ) as connection:
        connection.execute(query=query.format(sql.Identifier(TEST_DATABASE_NAME)))
