"""Тесты работают с настоящим сервисом и настоящей базой.

Перед запуском сервиса к пустой базе применяются миграции Alembic. Сервис
запускается отдельным процессом uvicorn, запросы идут по HTTP, а остаток и
резервы проверяются прямо в PostgreSQL. Для тестов создаётся отдельная база
lounge_test на сервере из docker-compose.yml, рабочая база не затрагивается.
"""

import psycopg
import pytest
from psycopg import sql

from tests.support.database import (
    TEST_DATABASE_NAME,
    DatabaseUrls,
    apply_migrations,
    database_urls,
    direct_url,
    server_url,
)
from tests.support.server import ServerProcess
from tests.support.storage import Storage


@pytest.fixture(scope="session")
def database():
    admin_url = direct_url(url=server_url())
    try:
        admin = psycopg.connect(conninfo=admin_url, autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as exc:
        pytest.exit(
            reason=f"PostgreSQL is not available ({exc}). Start it: docker compose up -d --wait db",
            returncode=2,
        )
    name = sql.Identifier(TEST_DATABASE_NAME)
    with admin:
        admin.execute(query=sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        admin.execute(query=sql.SQL("CREATE DATABASE {}").format(name))

    yield database_urls()

    with psycopg.connect(conninfo=admin_url, autocommit=True) as admin:
        admin.execute(query=sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))


@pytest.fixture
def storage(database: DatabaseUrls) -> Storage:
    return Storage(database_url=database.direct_url)


@pytest.fixture
def server(database: DatabaseUrls, tmp_path):
    """Сервис на чистом хранилище, свой на каждый тест."""
    yield from _run_server(database=database, log_path=tmp_path / "server.log")


@pytest.fixture(scope="module")
def shared_server(database: DatabaseUrls, tmp_path_factory):
    """Один сервис на модуль — для тестов, которые не меняют хранилище."""
    log_path = tmp_path_factory.mktemp("server") / "server.log"
    yield from _run_server(database=database, log_path=log_path)


def _run_server(*, database: DatabaseUrls, log_path):
    Storage(database_url=database.direct_url).wipe()
    apply_migrations(database=database)
    server = ServerProcess(database_url=database.app_url, log_path=log_path)
    server.start()
    yield server
    server.stop()
