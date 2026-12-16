"""Невалидные запросы: всегда 400 invalid_request, хранилище не меняется."""

import httpx
import pytest

from app.api.schemas import MAX_KEY_LENGTH, MAX_QUANTITY

INVALID_BODIES = {
    "empty body": b"",
    "broken json": b'{"quota_id":',
    "not utf-8": b'{"quota_id":"\xff","quantity":1}',
    "array": b'[{"quota_id":"LOUNGE-DAY-1","quantity":1}]',
    "string": b'"LOUNGE-DAY-1"',
    "missing quota_id": b'{"quantity":1}',
    "missing quantity": b'{"quota_id":"LOUNGE-DAY-1"}',
    "unknown field": b'{"quota_id":"LOUNGE-DAY-1","quantity":1,"comment":"x"}',
    "quota_id null": b'{"quota_id":null,"quantity":1}',
    "quota_id number": b'{"quota_id":1,"quantity":1}',
    "quota_id empty": b'{"quota_id":"","quantity":1}',
    "quota_id spaces": b'{"quota_id":"   ","quantity":1}',
    "quota_id too long": b'{"quota_id":"' + b"x" * 256 + b'","quantity":1}',
    "quantity zero": b'{"quota_id":"LOUNGE-DAY-1","quantity":0}',
    "quantity negative": b'{"quota_id":"LOUNGE-DAY-1","quantity":-1}',
    "quantity float": b'{"quota_id":"LOUNGE-DAY-1","quantity":3.0}',
    "quantity exponent": b'{"quota_id":"LOUNGE-DAY-1","quantity":1e0}',
    "quantity string": b'{"quota_id":"LOUNGE-DAY-1","quantity":"3"}',
    "quantity bool": b'{"quota_id":"LOUNGE-DAY-1","quantity":true}',
    "quantity null": b'{"quota_id":"LOUNGE-DAY-1","quantity":null}',
    "quantity NaN": b'{"quota_id":"LOUNGE-DAY-1","quantity":NaN}',
    "quantity over int4": f'{{"quota_id":"LOUNGE-DAY-1","quantity":{MAX_QUANTITY + 1}}}'.encode(),
    "quantity 5000 digits": b'{"quota_id":"LOUNGE-DAY-1","quantity":' + b"9" * 5000 + b"}",
}

INVALID_KEYS = {
    "empty": b"",
    "too long": b"k" * (MAX_KEY_LENGTH + 1),
    "non-ascii": "ключ".encode(),
}


def assert_invalid_request(response: httpx.Response) -> None:
    assert response.status_code == 400, response.text
    assert response.json()["code"] == "invalid_request"


@pytest.mark.parametrize("body", INVALID_BODIES.values(), ids=INVALID_BODIES.keys())
def test_invalid_body(shared_server, storage, body):
    assert_invalid_request(shared_server.post_reservation(body=body))
    assert storage.remaining() == 5
    assert storage.reservations_count() == 0


@pytest.mark.parametrize("key", INVALID_KEYS.values(), ids=INVALID_KEYS.keys())
def test_invalid_key(shared_server, storage, key):
    response = shared_server.post_reservation(
        body={"quota_id": "LOUNGE-DAY-1", "quantity": 1},
        idempotency_key=key,
    )

    assert_invalid_request(response)
    assert storage.reservations_count() == 0


def test_missing_key(shared_server, storage):
    response = shared_server.post_reservation(
        body={"quota_id": "LOUNGE-DAY-1", "quantity": 1},
        idempotency_key=None,
    )

    assert_invalid_request(response)
    assert storage.reservations_count() == 0


def test_key_of_max_length_is_valid(shared_server, storage):
    response = shared_server.post_reservation(
        body={"quota_id": "LOUNGE-DAY-1", "quantity": 1},
        idempotency_key="k" * MAX_KEY_LENGTH,
    )

    assert response.status_code == 201
    storage.reset()


def test_unknown_route_returns_json_error(shared_server):
    response = httpx.get(url=shared_server.base_url + "/no-such-route")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
