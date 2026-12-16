"""Таблицы квот и резервов, стартовая квота LOUNGE-DAY-1.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    quotas = op.create_table(
        "quotas",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("remaining", sa.Integer(), nullable=False),
        sa.CheckConstraint("remaining >= 0", name="quotas_remaining_non_negative"),
    )
    op.create_table(
        "reservations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("idempotency_key", sa.String(), nullable=False, unique=True),
        sa.Column(
            "quota_id",
            sa.String(),
            sa.ForeignKey("quotas.id", deferrable=True, initially="DEFERRED"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("quantity > 0", name="reservations_quantity_positive"),
    )
    op.bulk_insert(quotas, [{"id": "LOUNGE-DAY-1", "remaining": 5}])


def downgrade() -> None:
    op.drop_table("reservations")
    op.drop_table("quotas")
