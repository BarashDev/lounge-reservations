import http.client
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import IO

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESERVATIONS_PATH = "/lounge-reservations"
STARTUP_TIMEOUT_SECONDS = 20


@dataclass(frozen=True)
class RawResponse:
    status: int
    body: bytes


class ServerProcess:
    """Сервис в отдельном процессе uvicorn: настоящий HTTP и настоящий перезапуск."""

    def __init__(self, *, database_url: str, log_path: Path) -> None:
        self._database_url = database_url
        self._log_path = log_path
        self._port = _find_free_port()
        self._process: subprocess.Popen | None = None
        self._log: IO[bytes] | None = None

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._port}"

    def start(self) -> None:
        self._log = open(self._log_path, "ab")
        self._process = subprocess.Popen(
            args=[
                sys.executable, "-m", "uvicorn", "app.main:app",
                "--host", "127.0.0.1", "--port", str(self._port),
            ],
            cwd=PROJECT_ROOT,
            env={**os.environ, "DATABASE_URL": self._database_url},
            stdout=self._log,
            stderr=subprocess.STDOUT,
        )
        self._wait_until_ready()

    def stop(self) -> None:
        """Жёсткая остановка, как при падении сервиса."""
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

    def post_reservation(
        self,
        *,
        body: dict | bytes,
        idempotency_key: str | bytes | None = "key-1",
    ) -> httpx.Response:
        """POST /lounge-reservations. Байтовое тело отправляется как есть."""
        headers = {"Content-Type": "application/json"}
        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key
        content = body if isinstance(body, bytes) else None
        json = body if isinstance(body, dict) else None
        return httpx.post(
            url=self.base_url + RESERVATIONS_PATH,
            content=content,
            json=json,
            headers=headers,
            timeout=30,
        )

    def post_reservation_with_raw_key(self, *, idempotency_key: str) -> RawResponse:
        """Запрос через http.client: в отличие от httpx, он не трогает пробелы
        по краям значения заголовка."""
        body = b'{"quota_id":"LOUNGE-DAY-1","quantity":1}'
        connection = http.client.HTTPConnection(host="127.0.0.1", port=self._port, timeout=30)
        try:
            connection.putrequest(method="POST", url=RESERVATIONS_PATH)
            connection.putheader("Idempotency-Key", idempotency_key)
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Content-Length", str(len(body)))
            connection.endheaders(message_body=body)
            response = connection.getresponse()
            return RawResponse(status=response.status, body=response.read())
        finally:
            connection.close()

    def _wait_until_ready(self) -> None:
        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise RuntimeError(f"Server exited on startup:\n{self._read_log()}")
            try:
                # uvicorn принимает соединения только после старта приложения
                # (миграции уже применены), поэтому подойдёт любой ответ.
                httpx.get(url=self.base_url + "/", timeout=1)
                return
            except httpx.TransportError:
                time.sleep(0.1)
        self.stop()
        raise RuntimeError(f"Server did not start in time:\n{self._read_log()}")

    def _read_log(self) -> str:
        return self._log_path.read_text(errors="replace")


def _find_free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]
