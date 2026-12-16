from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Quota(Base):
    __tablename__ = "quotas"
    __table_args__ = (CheckConstraint("remaining >= 0", name="quotas_remaining_non_negative"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    remaining: Mapped[int]


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (CheckConstraint("quantity > 0", name="reservations_quantity_positive"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    # Резерв вставляется раньше, чем проверяется квота, поэтому внешний ключ
    # проверяется только при COMMIT.
    quota_id: Mapped[str] = mapped_column(
        ForeignKey("quotas.id", deferrable=True, initially="DEFERRED")
    )
    quantity: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def has_parameters(self, *, quota_id: str, quantity: int) -> bool:
        return self.quota_id == quota_id and self.quantity == quantity
