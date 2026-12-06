"""Add ticker_quarantines table for per-ticker news quarantine.

Replaces v1 news layer's strategy-halt action. Each row is one
(strategy_name, ticker) pair under quarantine; UNIQUE constraint
enforces a single active row per pair. The news service UPSERTs
fresh news events into the same row to extend `expires_at`.

Backfill: for every news_events row with action_taken='halt' AND
actioned_at >= now() - 24h, INSERT a corresponding ticker_quarantines
row. The post-migration script `scripts/unhalt_news_halted_strategies.py`
then unhalts the affected strategies; the now-quarantined ticker stays
blocked at the order layer.

Revision ID: 0007
Revises: 0006
Create Date: 2026-05-18
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ticker_quarantines",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "strategy_name",
            sa.String(128),
            sa.ForeignKey("strategies.name", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ticker", sa.String(32), nullable=False),
        sa.Column(
            "started_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column(
            "news_event_id",
            sa.dialects.postgresql.UUID(as_uuid=True),
            sa.ForeignKey("news_events.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.CheckConstraint(
            "source IN ('news', 'operator')",
            name="ck_ticker_quarantines_source",
        ),
        sa.UniqueConstraint("strategy_name", "ticker", name="uq_ticker_quarantines_pair"),
    )
    op.create_index(
        "ix_ticker_quarantines_expires_at",
        "ticker_quarantines",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_ticker_quarantines_strategy",
        "ticker_quarantines",
        ["strategy_name"],
        unique=False,
    )

    # ---- Backfill from news_events --------------------------------
    # For each halt within the last 24h, insert a quarantine row that
    # mirrors the halt's effective window. expires_at = actioned_at + 24h.
    op.execute(
        """
        INSERT INTO ticker_quarantines (
            strategy_name, ticker, started_at, expires_at,
            source, reason, news_event_id
        )
        SELECT
            action_strategy,
            action_ticker,
            actioned_at,
            actioned_at + INTERVAL '24 hours',
            'news',
            'backfilled from news_events on 0007 rollout',
            id
        FROM news_events
        WHERE action_taken = 'halt'
          AND action_strategy IS NOT NULL
          AND action_ticker IS NOT NULL
          AND actioned_at IS NOT NULL
          AND actioned_at >= NOW() - INTERVAL '24 hours'
        ON CONFLICT (strategy_name, ticker) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_index("ix_ticker_quarantines_strategy", table_name="ticker_quarantines")
    op.drop_index("ix_ticker_quarantines_expires_at", table_name="ticker_quarantines")
    op.drop_table("ticker_quarantines")
