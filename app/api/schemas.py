from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.db.models import Reservation

MAX_QUANTITY = 2_147_483_647  # предел INTEGER в PostgreSQL
MAX_KEY_LENGTH = 255

IdempotencyKey = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_KEY_LENGTH),
]


class ReservationRequest(BaseModel):
    # strict: без приведения типов, "3", 3.0 и true не станут числом 3.
    model_config = ConfigDict(strict=True, extra="forbid")

    quota_id: str = Field(min_length=1)
    quantity: int = Field(ge=1, le=MAX_QUANTITY)


class ReservationResponse(BaseModel):
    reservation_id: UUID
    quota_id: str
    quantity: int

    @classmethod
    def from_reservation(cls, *, reservation: Reservation) -> Self:
        return cls(
            reservation_id=reservation.id,
            quota_id=reservation.quota_id,
            quantity=reservation.quantity,
        )


class ErrorResponse(BaseModel):
    code: str
    message: str
