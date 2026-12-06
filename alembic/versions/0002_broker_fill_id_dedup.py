"""fills: broker_fill_id column + unique index for dedup

Revision ID: 0002
Revises: 0001
Create Date: 2026-05-15

Plan 6 deferred a proper `broker_fill_id` column for poll_open_orders
dedup; today we dedup by `(order_id, filled_at)` which is best-effort.
This migration adds a nullable column + unique partial index so the
poll job can switch to authoritative dedup as brokers expose stable
fill ids.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "fills",
        sa.Column("broker_fill_id", sa.String(length=128), nullable=True),
    )
    op.create_index(
        "ix_fills_broker_fill_id_unique",
        "fills",
        ["broker_fill_id"],
        unique=True,
        postgresql_where=sa.text("broker_fill_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_fills_broker_fill_id_unique", table_name="fills")
    op.drop_column("fills", "broker_fill_id")
