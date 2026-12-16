"""Одновременные запросы. Каждый сценарий повторяется несколько раз:
единичный прогон гонки может случайно пройти и на неверной реализации."""

import threading
from concurrent.futures import ThreadPoolExecutor

import httpx

from tests.support.storage import QUOTA_ID

ATTEMPTS = 20
THREE_PASSES = {"quota_id": QUOTA_ID, "quantity": 3}


def post_simultaneously(*, server, idempotency_keys: list[str]) -> list[httpx.Response]:
    barrier = threading.Barrier(parties=len(idempotency_keys))

    def post(idempotency_key: str) -> httpx.Response:
        barrier.wait()
        return server.post_reservation(idempotency_key=idempotency_key, body=THREE_PASSES)

    with ThreadPoolExecutor(max_workers=len(idempotency_keys)) as executor:
        return list(executor.map(post, idempotency_keys))


def test_different_keys_one_succeeds_other_gets_insufficient_capacity(shared_server, storage):
    for attempt in range(ATTEMPTS):
        storage.reset()

        responses = post_simultaneously(server=shared_server, idempotency_keys=["key-1", "key-2"])

        outcomes = sorted((response.status_code, response.json().get("code")) for response in responses)
        assert outcomes == [(201, None), (409, "insufficient_capacity")], f"attempt {attempt}"
        assert storage.remaining() == 2
        assert storage.reservations_count() == 1


def test_same_key_one_reservation_and_equal_responses(shared_server, storage):
    for attempt in range(ATTEMPTS):
        storage.reset()

        first, second = post_simultaneously(server=shared_server, idempotency_keys=["key-1", "key-1"])

        assert first.status_code == second.status_code == 201, f"attempt {attempt}"
        assert first.content == second.content
        assert storage.remaining() == 2
        assert storage.reservations_count() == 1
