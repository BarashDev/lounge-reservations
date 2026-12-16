import pytest

from app.api.schemas import MAX_KEY_LENGTH, MAX_QUANTITY
from tests.support.storage import QUOTA_ID


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(b"", id="empty body"),
        pytest.param(b'{"quota_id":', id="broken json"),
        pytest.param([], id="not an object"),
        pytest.param({"quota_id": QUOTA_ID}, id="missing quantity"),
        pytest.param({"quota_id": QUOTA_ID, "quantity": 1, "comment": "x"}, id="unknown field"),
        pytest.param({"quota_id": "", "quantity": 1}, id="empty quota_id"),
        pytest.param({"quota_id": 1, "quantity": 1}, id="numeric quota_id"),
        pytest.param({"quota_id": QUOTA_ID, "quantity": 0}, id="zero quantity"),
        pytest.param({"quota_id": QUOTA_ID, "quantity": 3.0}, id="float quantity"),
        pytest.param({"quota_id": QUOTA_ID, "quantity": "3"}, id="string quantity"),
        pytest.param({"quota_id": QUOTA_ID, "quantity": True}, id="boolean quantity"),
        pytest.param({"quota_id": QUOTA_ID, "quantity": MAX_QUANTITY + 1}, id="quantity over int4"),
    ],
)
def test_invalid_body(shared_server, storage, body):
    response = shared_server.post_reservation(idempotency_key="key-1", body=body)

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_request"
    assert storage.reservations_count() == 0


@pytest.mark.parametrize(
    "idempotency_key",
    [
        pytest.param(None, id="missing"),
        pytest.param("", id="empty"),
        pytest.param("k" * (MAX_KEY_LENGTH + 1), id="too long"),
    ],
)
def test_invalid_key(shared_server, storage, idempotency_key):
    response = shared_server.post_reservation(
        idempotency_key=idempotency_key, body={"quota_id": QUOTA_ID, "quantity": 1}
    )

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_request"
    assert storage.reservations_count() == 0
