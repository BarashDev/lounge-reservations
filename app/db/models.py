from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey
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

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    # Резерв вставляется до проверки квоты, поэтому ссылка проверяется при COMMIT.
    quota_id: Mapped[str] = mapped_column(
        ForeignKey("quotas.id", deferrable=True, initially="DEFERRED")
    )
    quantity: Mapped[int]

    def matches(self, *, quota_id: str, quantity: int) -> bool:
        return self.quota_id == quota_id and self.quantity == quantity
