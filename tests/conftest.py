"""Общие фикстуры.

Тесты работают с настоящим сервером: uvicorn запускается в отдельном процессе,
запросы идут по HTTP, а остаток и резервы проверяются прямо в PostgreSQL.
Так конкурентные запросы действительно выполняются параллельно, а перезапуск
сервиса — это настоящий перезапуск процесса.

Для тестов создаётся отдельная база (по умолчанию lounge_test) на том же
сервере PostgreSQL, что и в docker-compose.yml.
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from app.config import DEFAULT_DATABASE_URL

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASE_URL = os.environ.get("TEST_DATABASE_URL", DEFAULT_DATABASE_URL)
TEST_DB_NAME = os.environ.get("TEST_DATABASE_NAME", "lounge_test")
QUOTA_ID = "LOUNGE-DAY-1"


@pytest.fixture(scope="session")
def test_db_url():
    """Пустая отдельная база для всего прогона тестов."""
    if conninfo_to_dict(BASE_URL).get("dbname") == TEST_DB_NAME:
        pytest.exit("TEST_DATABASE_URL must point to a database other than the test one")
    try:
        admin = psycopg.connect(BASE_URL, autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as exc:
        pytest.exit(f"PostgreSQL is not available at {BASE_URL}: {exc}\n"
                    "Start it with: docker compose up -d db")
    name = sql.Identifier(TEST_DB_NAME)
    with admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(name))
    yield make_conninfo(BASE_URL, dbname=TEST_DB_NAME)
    with psycopg.connect(BASE_URL, autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))


class Storage:
    """Прямой доступ к хранилищу для проверок в тестах."""

    def __init__(self, url: str):
        self.url = url

    def _query(self, query: str, params: tuple = ()):
        with psycopg.connect(self.url, autocommit=True) as conn:
            return conn.execute(query, params).fetchone()

    def wipe(self) -> None:
        """Чистое хранилище: таблиц нет, сервис создаст их при старте."""
        with psycopg.connect(self.url, autocommit=True) as conn:
            conn.execute("DROP TABLE IF EXISTS reservations, quotas")

    def reset(self) -> None:
        """Состояние чистого хранилища без перезапуска сервера."""
        with psycopg.connect(self.url, autocommit=True) as conn:
            conn.execute("TRUNCATE reservations")
            conn.execute("UPDATE quotas SET remaining = 5 WHERE id = %s", (QUOTA_ID,))

    def remaining(self, quota_id: str = QUOTA_ID) -> int:
        return self._query("SELECT remaining FROM quotas WHERE id = %s", (quota_id,))[0]

    def reservations(self) -> int:
        return self._query("SELECT count(*) FROM reservations")[0]

    def reserved_quantity(self) -> int:
        return self._query("SELECT coalesce(sum(quantity), 0) FROM reservations")[0]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class ServerProcess:
    """Сервис в отдельном процессе uvicorn."""

    def __init__(self, database_url: str, log_path: Path):
        self.database_url = database_url
        self.log_path = log_path
        self.port = _free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._process: subprocess.Popen | None = None
        self._log = None

    def start(self) -> None:
        env = {**os.environ, "DATABASE_URL": self.database_url}
        self._log = open(self.log_path, "ab")
        self._process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app",
             "--host", "127.0.0.1", "--port", str(self.port), "--workers", "1"],
            cwd=PROJECT_ROOT, env=env, stdout=self._log, stderr=subprocess.STDOUT,
        )
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise RuntimeError(f"server exited on startup:\n{self.log_path.read_text()}")
            try:
                # Любой HTTP-ответ означает, что сервер принял соединение и
                # закончил инициализацию (lifespan выполняется до приёма запросов).
                httpx.get(f"{self.base_url}/health-probe", timeout=1)
                return
            except httpx.TransportError:
                time.sleep(0.1)
        self.stop()
        raise RuntimeError(f"server did not start in time:\n{self.log_path.read_text()}")

    def stop(self) -> None:
        """Жёсткая остановка процесса: имитирует падение сервиса."""
        if self._process is not None:
            self._process.kill()
            self._process.wait(timeout=10)
            self._process = None
        if self._log is not None:
            self._log.close()
            self._log = None

    def restart(self) -> None:
        self.stop()
        self.start()

    def reserve(self, key: str | None, body, **kwargs) -> httpx.Response:
        headers = {} if key is None else {"Idempotency-Key": key}
        if isinstance(body, (bytes, str)):
            return httpx.post(f"{self.base_url}/lounge-reservations",
                              content=body, headers={**headers, "Content-Type": "application/json"},
                              timeout=30, **kwargs)
        return httpx.post(f"{self.base_url}/lounge-reservations",
                          json=body, headers=headers, timeout=30, **kwargs)


@pytest.fixture
def storage(test_db_url) -> Storage:
    return Storage(test_db_url)


@pytest.fixture
def server(test_db_url, tmp_path):
    """Сервис, запущенный на чистом хранилище."""
    Storage(test_db_url).wipe()
    process = ServerProcess(test_db_url, tmp_path / "server.log")
    process.start()
    yield process
    process.stop()


@pytest.fixture(scope="module")
def shared_server(test_db_url, tmp_path_factory):
    """Один сервис на модуль — для тестов, которые не меняют хранилище."""
    Storage(test_db_url).wipe()
    process = ServerProcess(test_db_url, tmp_path_factory.mktemp("server") / "server.log")
    process.start()
    yield process
    process.stop()
