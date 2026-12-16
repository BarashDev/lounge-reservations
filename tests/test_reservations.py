from unittest.mock import ANY

import pytest

from tests.support.storage import QUOTA_ID

THREE_PASSES = {"quota_id": QUOTA_ID, "quantity": 3}


def test_reservation_created(server, storage):
    response = server.post_reservation(idempotency_key="key-1", body=THREE_PASSES)

    assert response.status_code == 201
    assert response.json() == {"reservation_id": ANY, "quota_id": QUOTA_ID, "quantity": 3}
    assert storage.remaining() == 2
    assert storage.reservations_count() == 1


def test_whole_remaining_can_be_reserved(server, storage):
    response = server.post_reservation(
        idempotency_key="key-1", body={"quota_id": QUOTA_ID, "quantity": 5}
    )

    assert response.status_code == 201
    assert storage.remaining() == 0


def test_retry_after_restart_returns_same_response(server, storage):
    first = server.post_reservation(idempotency_key="key-1", body=THREE_PASSES)

    server.restart()
    retry = server.post_reservation(idempotency_key="key-1", body=THREE_PASSES)

    assert retry.status_code == 201
    assert retry.content == first.content
    assert storage.remaining() == 2
    assert storage.reservations_count() == 1


@pytest.mark.parametrize(
    "other_body",
    [
        pytest.param({"quota_id": QUOTA_ID, "quantity": 2}, id="other quantity"),
        pytest.param({"quota_id": "UNKNOWN", "quantity": 3}, id="unknown quota"),
    ],
)
def test_same_key_with_other_parameters_is_conflict(server, storage, other_body):
    server.post_reservation(idempotency_key="key-1", body=THREE_PASSES)

    response = server.post_reservation(idempotency_key="key-1", body=other_body)

    assert response.status_code == 409
    assert response.json()["code"] == "idempotency_conflict"
    assert storage.remaining() == 2
    assert storage.reservations_count() == 1


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        pytest.param(
            {"quota_id": QUOTA_ID, "quantity": 6}, 409, "insufficient_capacity",
            id="insufficient capacity",
        ),
        pytest.param(
            {"quota_id": "LOUNGE-DAY-404", "quantity": 1}, 404, "unknown_quota",
            id="unknown quota",
        ),
    ],
)
def test_rejected_request_changes_nothing(server, storage, body, status, code):
    response = server.post_reservation(idempotency_key="key-1", body=body)

    assert response.status_code == status
    assert response.json()["code"] == code
    assert storage.remaining() == 5
    assert storage.reservations_count() == 0


def test_key_of_rejected_request_stays_free(server, storage):
    server.post_reservation(idempotency_key="key-1", body={"quota_id": QUOTA_ID, "quantity": 6})

    response = server.post_reservation(idempotency_key="key-1", body=THREE_PASSES)

    assert response.status_code == 201
    assert storage.remaining() == 2


def test_request_format_is_checked_before_key(server, storage):
    server.post_reservation(idempotency_key="key-1", body=THREE_PASSES)

    response = server.post_reservation(
        idempotency_key="key-1", body={"quota_id": QUOTA_ID, "quantity": "3"}
    )

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_request"
    assert storage.remaining() == 2
    assert storage.reservations_count() == 1


def test_whitespace_around_key_is_ignored(server, storage):
    first = server.post_reservation_with_raw_key(idempotency_key="key-1")
    retry = server.post_reservation_with_raw_key(idempotency_key="  key-1\t")

    assert retry.status == 201
    assert retry.body == first.body
    assert storage.reservations_count() == 1


def test_whitespace_only_key_is_invalid(server, storage):
    response = server.post_reservation_with_raw_key(idempotency_key="   ")

    assert response.status == 400
    assert storage.reservations_count() == 0
