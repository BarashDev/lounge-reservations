"""Тесты работают с настоящим сервисом и настоящей базой.

Сервис запускается отдельным процессом uvicorn, запросы идут по HTTP, а остаток
и резервы проверяются прямо в PostgreSQL. Для тестов создаётся отдельная база
lounge_test на сервере из docker-compose.yml, рабочая база не затрагивается.
"""

import os

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from app.settings import DEFAULT_DATABASE_URL
from tests.support.server import ServerProcess
from tests.support.storage import Storage

ADMIN_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", DEFAULT_DATABASE_URL)
TEST_DATABASE_NAME = "lounge_test"


@pytest.fixture(scope="session")
def test_database_url():
    try:
        admin = psycopg.connect(conninfo=ADMIN_DATABASE_URL, autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as exc:
        pytest.exit(
            reason=f"PostgreSQL is not available ({exc}). Start it: docker compose up -d --wait db",
            returncode=2,
        )
    database = sql.Identifier(TEST_DATABASE_NAME)
    with admin:
        admin.execute(query=sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(database))
        admin.execute(query=sql.SQL("CREATE DATABASE {}").format(database))

    yield make_conninfo(conninfo=ADMIN_DATABASE_URL, dbname=TEST_DATABASE_NAME)

    with psycopg.connect(conninfo=ADMIN_DATABASE_URL, autocommit=True) as admin:
        admin.execute(query=sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(database))


@pytest.fixture
def storage(test_database_url) -> Storage:
    return Storage(database_url=test_database_url)


@pytest.fixture
def server(test_database_url, tmp_path):
    """Сервис на чистом хранилище, свой на каждый тест."""
    yield from _run_server(database_url=test_database_url, log_path=tmp_path / "server.log")


@pytest.fixture(scope="module")
def shared_server(test_database_url, tmp_path_factory):
    """Один сервис на модуль — для тестов, которые не меняют хранилище."""
    log_path = tmp_path_factory.mktemp("server") / "server.log"
    yield from _run_server(database_url=test_database_url, log_path=log_path)


def _run_server(*, database_url: str, log_path):
    Storage(database_url=database_url).wipe()
    server = ServerProcess(database_url=database_url, log_path=log_path)
    server.start()
    yield server
    server.stop()
