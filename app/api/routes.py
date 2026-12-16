from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, status

from app.api.schemas import (
    ErrorResponse,
    IdempotencyKey,
    ReservationRequest,
    ReservationResponse,
)
from app.services.reservations import ReservationService

router = APIRouter()


def get_reservation_service(request: Request) -> ReservationService:
    return request.app.state.reservation_service


@router.post(
    "/lounge-reservations",
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
    },
)
def create_reservation(
    payload: ReservationRequest,
    idempotency_key: Annotated[IdempotencyKey, Header(alias="Idempotency-Key")],
    service: Annotated[ReservationService, Depends(get_reservation_service)],
) -> ReservationResponse:
    # Заголовок и тело FastAPI проверяет до вызова функции, то есть до поиска по ключу.
    # Функция синхронная, поэтому FastAPI выполняет её в пуле потоков.
    reservation = service.reserve(
        idempotency_key=idempotency_key,
        quota_id=payload.quota_id,
        quantity=payload.quantity,
    )
    return ReservationResponse.from_reservation(reservation=reservation)
