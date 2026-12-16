from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.domain import Reservation

# Верхняя граница типа INTEGER в PostgreSQL.
MAX_QUANTITY = 2_147_483_647
MAX_KEY_LENGTH = 255
MAX_QUOTA_ID_LENGTH = 255

# Пробелы по краям отрезаются, пробелы внутри остаются частью ключа.
# Допускаются только печатные ASCII-символы.
IdempotencyKey = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=MAX_KEY_LENGTH,
        pattern=r"^[\x20-\x7E]+$",
    ),
]

# Хотя бы один непробельный символ. Пробелы не отрезаются: идентификатор
# сравнивается с квотой как есть.
QuotaId = Annotated[
    str,
    StringConstraints(min_length=1, max_length=MAX_QUOTA_ID_LENGTH, pattern=r"\S"),
]


class ReservationRequest(BaseModel):
    # strict: без приведения типов, "3", 3.0 и true не считаются целым числом.
    model_config = ConfigDict(strict=True, extra="forbid")

    quota_id: QuotaId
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
