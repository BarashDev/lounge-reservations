from uuid import uuid4

from psycopg_pool import ConnectionPool

from app.db.repository import ReservationRepository
from app.domain import (
    IdempotencyConflict,
    InsufficientCapacity,
    Reservation,
    ReservationError,
    UnknownQuota,
)


class ReservationService:
    def __init__(self, *, pool: ConnectionPool) -> None:
        self._pool = pool

    def reserve(self, *, idempotency_key: str, quota_id: str, quantity: int) -> Reservation:
        """Создаёт резерв или возвращает созданный ранее по тому же ключу.

        Всё происходит в одной транзакции: сначала занимаем ключ, потом
        списываем остаток. Выход из блока `with` без исключения — COMMIT,
        с исключением — ROLLBACK. Почему шаги идут именно в таком порядке,
        описано в README.
        """
        reservation = Reservation(
            id=uuid4(),
            idempotency_key=idempotency_key,
            quota_id=quota_id,
            quantity=quantity,
        )
        with self._pool.connection() as connection:
            repository = ReservationRepository(connection=connection)

            if not repository.add_if_key_is_free(reservation=reservation):
                return self._find_previous_result(repository=repository, candidate=reservation)

            if not repository.take_capacity(quota_id=quota_id, quantity=quantity):
                raise self._capacity_error(repository=repository, quota_id=quota_id)

            return reservation

    @staticmethod
    def _find_previous_result(
        *, repository: ReservationRepository, candidate: Reservation
    ) -> Reservation:
        previous = repository.get_by_idempotency_key(idempotency_key=candidate.idempotency_key)
        if previous is None:
            raise RuntimeError("idempotency key is taken, but its reservation is missing")
        if not previous.has_parameters(quota_id=candidate.quota_id, quantity=candidate.quantity):
            raise IdempotencyConflict()
        return previous

    @staticmethod
    def _capacity_error(*, repository: ReservationRepository, quota_id: str) -> ReservationError:
        if repository.quota_exists(quota_id=quota_id):
            return InsufficientCapacity()
        return UnknownQuota()
