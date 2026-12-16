from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Reservation:
    id: UUID
    idempotency_key: str
    quota_id: str
    quantity: int

    def has_parameters(self, *, quota_id: str, quantity: int) -> bool:
        return self.quota_id == quota_id and self.quantity == quantity


class ReservationError(Exception):
    """Запрос на резерв корректен, но выполнить его нельзя."""


class IdempotencyConflict(ReservationError):
    """Ключ уже использован успешным запросом с другими параметрами."""


class InsufficientCapacity(ReservationError):
    """В квоте не хватает свободных проходов."""


class UnknownQuota(ReservationError):
    """Квоты с таким идентификатором нет."""
