"""Add news_events table for the defensive news layer.

One row per Alpaca news event we've ever ingested. Dedup is enforced
by the (provider, provider_event_id) unique constraint. The
news_ingest_job poll loop relies on this uniqueness for idempotency.

The action_taken column records what (if anything) the
news_action_service did when this event landed. NULL means "not yet
processed". Non-NULL values: 'halt', 'skip_cooldown',
'skip_already_halted', 'skip_no_overlap'.

Revision ID: 0006
Revises: 0005
Create Date: 2026-05-17
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "news_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("provider_event_id", sa.String(128), nullable=False),
        sa.Column(
            "received_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("published_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("headline", sa.Text, nullable=False),
        sa.Column("summary", sa.Text, nullable=False, server_default=""),
        sa.Column("url", sa.Text, nullable=False, server_default=""),
        sa.Column(
            "tickers",
            postgresql.ARRAY(sa.String(32)),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("action_taken", sa.String(32), nullable=True),
        sa.Column("action_strategy", sa.String(128), nullable=True),
        sa.Column("action_ticker", sa.String(32), nullable=True),
        sa.Column("actioned_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.UniqueConstraint("provider", "provider_event_id", name="uq_news_provider_event_id"),
    )
    op.create_index(
        "ix_news_events_received_at",
        "news_events",
        ["received_at"],
        postgresql_using="btree",
        unique=False,
    )
    op.create_index(
        "ix_news_events_action_strategy_actioned_at",
        "news_events",
        ["action_strategy", "actioned_at"],
        unique=False,
        postgresql_where=sa.text("action_strategy IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_news_events_action_strategy_actioned_at", table_name="news_events")
    op.drop_index("ix_news_events_received_at", table_name="news_events")
    op.drop_table("news_events")
