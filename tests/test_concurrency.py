"""Конкурентные сценарии.

Запросы стартуют одновременно (threading.Barrier) и идут в сервис по HTTP.
Каждый сценарий повторяется несколько раундов: одиночный прогон гонки может
случайно пройти и на неправильной реализации.
"""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import httpx

from tests.support.storage import DEFAULT_QUOTA_ID

ROUNDS = 20


def run_simultaneously(
    *, count: int, request: Callable[[int], httpx.Response]
) -> list[httpx.Response]:
    barrier = threading.Barrier(parties=count)

    def worker(index: int) -> httpx.Response:
        barrier.wait()
        return request(index)

    with ThreadPoolExecutor(max_workers=count) as executor:
        return list(executor.map(worker, range(count)))


def test_two_requests_with_different_keys_one_wins(server, storage):
    for round_number in range(ROUNDS):
        storage.reset()

        responses = run_simultaneously(
            count=2,
            request=lambda index: server.post_reservation(
                body={"quota_id": DEFAULT_QUOTA_ID, "quantity": 3},
                idempotency_key=f"round-{round_number}-client-{index}",
            ),
        )

        statuses = sorted(response.status_code for response in responses)
        assert statuses == [201, 409], f"round {round_number}"
        rejected = next(response for response in responses if response.status_code == 409)
        assert rejected.json()["code"] == "insufficient_capacity"
        assert storage.remaining() == 2
        assert storage.reservations_count() == 1


def test_two_identical_requests_with_same_key_make_one_reservation(server, storage):
    for round_number in range(ROUNDS):
        storage.reset()

        responses = run_simultaneously(
            count=2,
            request=lambda _: server.post_reservation(
                body={"quota_id": DEFAULT_QUOTA_ID, "quantity": 3},
                idempotency_key=f"round-{round_number}",
            ),
        )

        assert [response.status_code for response in responses] == [201, 201], f"round {round_number}"
        assert responses[0].content == responses[1].content
        assert storage.remaining() == 2
        assert storage.reservations_count() == 1


def test_many_simultaneous_requests_never_oversell(server, storage):
    """10 одновременных запросов по 1 проходу: ровно 5 успехов, остаток 0."""
    for round_number in range(5):
        storage.reset()

        responses = run_simultaneously(
            count=10,
            request=lambda index: server.post_reservation(
                body={"quota_id": DEFAULT_QUOTA_ID, "quantity": 1},
                idempotency_key=f"round-{round_number}-client-{index}",
            ),
        )

        statuses = [response.status_code for response in responses]
        assert statuses.count(201) == 5, f"round {round_number}: {statuses}"
        assert statuses.count(409) == 5
        assert storage.remaining() == 0
        assert storage.reserved_quantity() == 5
