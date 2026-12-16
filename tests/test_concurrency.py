"""Конкурентные сценарии.

Запросы стартуют одновременно через threading.Barrier и идут в сервер по HTTP.
Каждый сценарий повторяется несколько раундов: одиночный прогон гонки может
случайно пройти и при неверной реализации.
"""

import threading
from concurrent.futures import ThreadPoolExecutor

from tests.conftest import QUOTA_ID

ROUNDS = 20


def run_concurrently(count: int, call):
    barrier = threading.Barrier(count)

    def worker(index: int):
        barrier.wait()
        return call(index)

    with ThreadPoolExecutor(max_workers=count) as executor:
        return list(executor.map(worker, range(count)))


def test_two_requests_with_different_keys_one_wins(server, storage):
    for round_no in range(ROUNDS):
        storage.reset()

        responses = run_concurrently(
            2, lambda i: server.reserve(f"r{round_no}-k{i}", {"quota_id": QUOTA_ID, "quantity": 3})
        )

        statuses = sorted(r.status_code for r in responses)
        assert statuses == [201, 409], f"round {round_no}"
        failed = next(r for r in responses if r.status_code == 409)
        assert failed.json()["code"] == "insufficient_capacity"
        assert storage.remaining() == 2
        assert storage.reservations() == 1


def test_two_identical_requests_with_same_key_make_one_reservation(server, storage):
    for round_no in range(ROUNDS):
        storage.reset()

        responses = run_concurrently(
            2, lambda _: server.reserve(f"r{round_no}-same", {"quota_id": QUOTA_ID, "quantity": 3})
        )

        assert [r.status_code for r in responses] == [201, 201], f"round {round_no}"
        assert responses[0].content == responses[1].content
        assert storage.remaining() == 2
        assert storage.reservations() == 1


def test_many_requests_never_oversell(server, storage):
    """10 одновременных запросов по 1 проходу: ровно 5 успехов, остаток 0."""
    for round_no in range(5):
        storage.reset()

        responses = run_concurrently(
            10, lambda i: server.reserve(f"r{round_no}-m{i}", {"quota_id": QUOTA_ID, "quantity": 1})
        )

        statuses = [r.status_code for r in responses]
        assert statuses.count(201) == 5, f"round {round_no}: {statuses}"
        assert statuses.count(409) == 5
        assert storage.remaining() == 0
        assert storage.reservations() == 5
        assert storage.reserved_quantity() == 5
