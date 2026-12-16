from uuid import UUID

from tests.support.storage import DEFAULT_QUOTA_ID

THREE_PASSES = {"quota_id": DEFAULT_QUOTA_ID, "quantity": 3}


def test_success_creates_reservation_and_decrements_once(server, storage):
    response = server.post_reservation(body=THREE_PASSES)

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"reservation_id", "quota_id", "quantity"}
    assert UUID(body["reservation_id"])
    assert body["quota_id"] == DEFAULT_QUOTA_ID
    assert body["quantity"] == 3
    assert storage.remaining() == 2
    assert storage.reservations_count() == 1


def test_replay_returns_same_status_and_body(server, storage):
    first = server.post_reservation(body=THREE_PASSES)
    replay = server.post_reservation(body=THREE_PASSES)

    assert first.status_code == replay.status_code == 201
    assert replay.content == first.content
    assert storage.remaining() == 2
    assert storage.reservations_count() == 1


def test_replay_with_reordered_fields_is_same_request(server, storage):
    first = server.post_reservation(body=b'{"quota_id":"LOUNGE-DAY-1","quantity":3}')
    replay = server.post_reservation(body=b'{ "quantity": 3, "quota_id": "LOUNGE-DAY-1" }')

    assert replay.status_code == 201
    assert replay.content == first.content
    assert storage.reservations_count() == 1


def test_replay_after_restart(server, storage):
    """Ответ потерян, сервис перезапущен, клиент повторяет запрос."""
    first = server.post_reservation(body=THREE_PASSES)

    server.restart()
    replay = server.post_reservation(body=THREE_PASSES)

    assert replay.status_code == 201
    assert replay.content == first.content
    assert storage.remaining() == 2
    assert storage.reservations_count() == 1


def test_restart_keeps_remaining_capacity(server, storage):
    server.post_reservation(body=THREE_PASSES)

    server.restart()
    response = server.post_reservation(body=THREE_PASSES, idempotency_key="key-2")

    assert response.status_code == 409
    assert response.json()["code"] == "insufficient_capacity"
    assert storage.remaining() == 2


def test_same_key_with_other_quantity_is_conflict(server, storage):
    server.post_reservation(body=THREE_PASSES)

    response = server.post_reservation(body={"quota_id": DEFAULT_QUOTA_ID, "quantity": 2})

    assert response.status_code == 409
    assert response.json()["code"] == "idempotency_conflict"
    assert storage.remaining() == 2
    assert storage.reservations_count() == 1


def test_same_key_with_unknown_quota_is_conflict(server, storage):
    """Конфликт по ключу проверяется раньше, чем существование квоты."""
    server.post_reservation(body=THREE_PASSES)

    response = server.post_reservation(body={"quota_id": "UNKNOWN", "quantity": 3})

    assert response.status_code == 409
    assert response.json()["code"] == "idempotency_conflict"


def test_insufficient_capacity(server, storage):
    response = server.post_reservation(body={"quota_id": DEFAULT_QUOTA_ID, "quantity": 6})

    assert response.status_code == 409
    assert response.json()["code"] == "insufficient_capacity"
    assert storage.remaining() == 5
    assert storage.reservations_count() == 0


def test_whole_quota_can_be_reserved(server, storage):
    response = server.post_reservation(body={"quota_id": DEFAULT_QUOTA_ID, "quantity": 5})

    assert response.status_code == 201
    assert storage.remaining() == 0


def test_unknown_quota(server, storage):
    response = server.post_reservation(body={"quota_id": "LOUNGE-DAY-404", "quantity": 1})

    assert response.status_code == 404
    assert response.json()["code"] == "unknown_quota"
    assert storage.remaining() == 5
    assert storage.reservations_count() == 0


def test_blank_quota_id_is_unknown_quota(server, storage):
    """Непустая строка из пробелов проходит валидацию, но такой квоты нет."""
    response = server.post_reservation(body={"quota_id": "   ", "quantity": 1})

    assert response.status_code == 404
    assert response.json()["code"] == "unknown_quota"


def test_failed_request_does_not_pin_key(server, storage):
    """Ключ закрепляется только успешным запросом."""
    server.post_reservation(body={"quota_id": DEFAULT_QUOTA_ID, "quantity": 6})

    response = server.post_reservation(body=THREE_PASSES)

    assert response.status_code == 201
    assert storage.remaining() == 2


def test_invalid_body_with_used_key_is_invalid_request(server, storage):
    """Формат запроса проверяется до поиска по ключу."""
    server.post_reservation(body=THREE_PASSES)

    response = server.post_reservation(body={"quota_id": DEFAULT_QUOTA_ID, "quantity": "3"})

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_request"
    assert storage.reservations_count() == 1


def test_whitespace_around_key_is_not_part_of_key(server, storage):
    first = server.post_reservation_with_raw_key(idempotency_key="abc")
    replay = server.post_reservation_with_raw_key(idempotency_key="  abc\t")

    assert first.status == replay.status == 201
    assert replay.body == first.body
    assert storage.reservations_count() == 1


def test_whitespace_inside_key_is_part_of_key(server, storage):
    with_space = server.post_reservation_with_raw_key(idempotency_key="a b")
    without_space = server.post_reservation_with_raw_key(idempotency_key="ab")

    assert with_space.status == without_space.status == 201
    assert with_space.body != without_space.body
    assert storage.reservations_count() == 2


def test_whitespace_only_key_is_invalid(server, storage):
    response = server.post_reservation_with_raw_key(idempotency_key="   ")

    assert response.status == 400
    assert b'"invalid_request"' in response.body
    assert storage.reservations_count() == 0
