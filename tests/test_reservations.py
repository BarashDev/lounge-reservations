import http.client
import uuid
from urllib.parse import urlsplit

from tests.conftest import QUOTA_ID

VALID = {"quota_id": QUOTA_ID, "quantity": 3}


def test_success_creates_reservation_and_decrements_once(server, storage):
    response = server.reserve("key-1", VALID)

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"reservation_id", "quota_id", "quantity"}
    uuid.UUID(body["reservation_id"])
    assert body["quota_id"] == QUOTA_ID
    assert body["quantity"] == 3
    assert storage.remaining() == 2
    assert storage.reservations() == 1


def test_replay_returns_same_status_and_body(server, storage):
    first = server.reserve("key-1", VALID)
    second = server.reserve("key-1", VALID)

    assert first.status_code == second.status_code == 201
    assert second.content == first.content
    assert storage.remaining() == 2
    assert storage.reservations() == 1


def test_replay_with_reordered_fields_is_the_same_request(server, storage):
    first = server.reserve("key-1", b'{"quota_id":"LOUNGE-DAY-1","quantity":3}')
    second = server.reserve("key-1", b'{ "quantity": 3, "quota_id": "LOUNGE-DAY-1" }')

    assert second.status_code == 201
    assert second.content == first.content
    assert storage.reservations() == 1


def test_replay_after_restart(server, storage):
    """Ответ потерян, сервис перезапущен, клиент повторяет запрос."""
    first = server.reserve("key-1", VALID)
    assert first.status_code == 201

    server.restart()

    replay = server.reserve("key-1", VALID)
    assert replay.status_code == 201
    assert replay.content == first.content
    # Перезапуск не сбросил квоту к начальному значению.
    assert storage.remaining() == 2
    assert storage.reservations() == 1
    # Сервис после перезапуска видит актуальный остаток.
    other = server.reserve("key-2", VALID)
    assert other.status_code == 409
    assert other.json()["code"] == "insufficient_capacity"


def test_same_key_with_other_params_is_conflict(server, storage):
    assert server.reserve("key-1", VALID).status_code == 201

    for other in (
        {"quota_id": QUOTA_ID, "quantity": 2},
        {"quota_id": "UNKNOWN", "quantity": 3},  # конфликт ключа важнее неизвестной квоты
    ):
        response = server.reserve("key-1", other)
        assert response.status_code == 409
        assert response.json()["code"] == "idempotency_conflict"

    assert storage.remaining() == 2
    assert storage.reservations() == 1


def test_insufficient_capacity(server, storage):
    response = server.reserve("key-1", {"quota_id": QUOTA_ID, "quantity": 6})

    assert response.status_code == 409
    assert response.json()["code"] == "insufficient_capacity"
    assert storage.remaining() == 5
    assert storage.reservations() == 0


def test_whole_quota_can_be_reserved(server, storage):
    response = server.reserve("key-1", {"quota_id": QUOTA_ID, "quantity": 5})

    assert response.status_code == 201
    assert storage.remaining() == 0


def test_unknown_quota(server, storage):
    response = server.reserve("key-1", {"quota_id": "LOUNGE-DAY-404", "quantity": 1})

    assert response.status_code == 404
    assert response.json()["code"] == "unknown_quota"
    assert storage.remaining() == 5
    assert storage.reservations() == 0


def test_failed_request_does_not_pin_key(server, storage):
    """Ключ закрепляется только успешным запросом."""
    failed = server.reserve("key-1", {"quota_id": QUOTA_ID, "quantity": 6})
    assert failed.status_code == 409

    succeeded = server.reserve("key-1", VALID)
    assert succeeded.status_code == 201
    assert storage.remaining() == 2


def test_invalid_body_with_used_key_is_invalid_request(server, storage):
    """Формат проверяется до поиска по ключу."""
    assert server.reserve("key-1", VALID).status_code == 201

    response = server.reserve("key-1", {"quota_id": QUOTA_ID, "quantity": "3"})

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_request"
    assert storage.reservations() == 1


def _raw_post(base_url: str, key: str) -> tuple[int, bytes]:
    """Запрос через http.client: в отличие от httpx, он отправляет пробелы
    по краям значения заголовка как есть."""
    parts = urlsplit(base_url)
    conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=30)
    try:
        conn.putrequest("POST", "/lounge-reservations")
        conn.putheader("Idempotency-Key", key)
        body = b'{"quota_id":"LOUNGE-DAY-1","quantity":1}'
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(len(body)))
        conn.endheaders(body)
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def test_key_edge_whitespace_is_not_part_of_key(server, storage):
    status, first = _raw_post(server.base_url, "abc")
    assert status == 201

    status, replay = _raw_post(server.base_url, "  abc\t")
    assert status == 201
    assert replay == first
    assert storage.reservations() == 1


def test_key_inner_whitespace_is_part_of_key(server, storage):
    status_1, first = _raw_post(server.base_url, "a b")
    status_2, second = _raw_post(server.base_url, "ab")

    assert status_1 == status_2 == 201
    assert first != second
    assert storage.reservations() == 2


def test_whitespace_only_key_is_invalid(server, storage):
    status, body = _raw_post(server.base_url, "   ")

    assert status == 400
    assert b'"invalid_request"' in body
    assert storage.reservations() == 0
