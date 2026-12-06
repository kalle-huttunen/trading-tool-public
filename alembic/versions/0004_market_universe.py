"""market_universe + market_universe_history (schema only)

Revision ID: 0004
Revises: 0003
Create Date: 2026-05-16

Schema only — no data seed. The per-market universe is populated by
operators running `make onboard-strategies` after deploy (which calls
market_universe_service.seed_from_strategies). Keeping the migration
data-free preserves the project invariant that no migration writes
into `markets` or anything referencing it, so the test DB stays fresh
between sessions and the publisher-cleanup helper in
tests/integration/test_realtime_publishers.py keeps working.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "market_universe",
        sa.Column("market_code", sa.String(16), nullable=False),
        sa.Column("ticker", sa.String(32), nullable=False),
        sa.Column(
            "created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("created_by", sa.String(128), nullable=False),
        sa.PrimaryKeyConstraint("market_code", "ticker", name="pk_market_universe"),
        sa.ForeignKeyConstraint(
            ["market_code"],
            ["markets.code"],
            name="fk_market_universe_market_code",
            ondelete="CASCADE",
        ),
    )

    op.create_table(
        "market_universe_history",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("market_code", sa.String(16), nullable=False),
        sa.Column("ticker", sa.String(32), nullable=False),
        sa.Column("action", sa.String(8), nullable=False),
        sa.Column(
            "changed_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("changed_by", sa.String(128), nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.CheckConstraint(
            "action IN ('add', 'remove')",
            name="ck_market_universe_history_action",
        ),
    )
    op.create_index(
        "ix_market_universe_history_market_code",
        "market_universe_history",
        ["market_code"],
    )


def downgrade() -> None:
    op.drop_index("ix_market_universe_history_market_code", table_name="market_universe_history")
    op.drop_table("market_universe_history")
    op.drop_table("market_universe")
