"""Тесты обращаются к сервису по HTTP, а состояние проверяют прямо в PostgreSQL.

Сервис запускается отдельным процессом uvicorn на отдельной базе lounge_test.
"""

import psycopg
import pytest

from tests.support.database import (
    APP_DATABASE_URL,
    DIRECT_DATABASE_URL,
    apply_migrations,
    drop_test_database,
    recreate_test_database,
)
from tests.support.server import ServerProcess
from tests.support.storage import Storage


@pytest.fixture(scope="session", autouse=True)
def isolated_database():
    try:
        recreate_test_database()
    except psycopg.OperationalError as exc:
        pytest.exit(
            reason=f"PostgreSQL is not available ({exc}). Start it: docker compose up -d --wait db",
            returncode=2,
        )
    yield
    drop_test_database()


@pytest.fixture
def storage() -> Storage:
    return Storage(database_url=DIRECT_DATABASE_URL)


@pytest.fixture
def server(tmp_path):
    """Сервис на чистом хранилище, свой на каждый тест."""
    yield from _run_server(log_path=tmp_path / "server.log")


@pytest.fixture(scope="module")
def _module_server(tmp_path_factory):
    yield from _run_server(log_path=tmp_path_factory.mktemp("server") / "server.log")


@pytest.fixture
def shared_server(_module_server, storage):
    """Один сервис на модуль, хранилище сбрасывается перед каждым тестом."""
    storage.reset()
    return _module_server


def _run_server(*, log_path):
    Storage(database_url=DIRECT_DATABASE_URL).wipe()
    apply_migrations()
    server = ServerProcess(database_url=APP_DATABASE_URL, log_path=log_path)
    server.start()
    yield server
    server.stop()
