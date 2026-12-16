from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.db.models import Reservation

# Верхняя граница типа INTEGER в PostgreSQL: большее значение база не примет.
MAX_QUANTITY = 2_147_483_647
MAX_KEY_LENGTH = 255
MAX_QUOTA_ID_LENGTH = 255

# Пробелы по краям отрезаются, пробелы внутри остаются частью ключа.
IdempotencyKey = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_KEY_LENGTH),
]


class ReservationRequest(BaseModel):
    # strict: принимаются только значения нужного JSON-типа, без преобразований.
    # Например, "3", 3.0 и true в поле quantity — ошибка, а не число 3.
    model_config = ConfigDict(strict=True, extra="forbid")

    quota_id: Annotated[str, StringConstraints(min_length=1, max_length=MAX_QUOTA_ID_LENGTH)]
    quantity: Annotated[int, Field(ge=1, le=MAX_QUANTITY)]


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
