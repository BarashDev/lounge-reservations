class ReservationError(Exception):
    """Запрос на резерв корректен, но выполнить его нельзя."""


class IdempotencyConflict(ReservationError):
    """Ключ уже использован успешным запросом с другими параметрами."""


class InsufficientCapacity(ReservationError):
    """В квоте не хватает свободных проходов."""


class UnknownQuota(ReservationError):
    """Квоты с таким идентификатором нет."""
