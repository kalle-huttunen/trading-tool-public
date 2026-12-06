"""system_settings_history: add reason column (required text)

Revision ID: 0003
Revises: 0002
Create Date: 2026-05-16

Spec 2026-05-16-settings-write-path-design.md adds a write path to the
/settings page. Every write records a free-text reason; this column is
NOT NULL because the table has zero writes today (no backfill needed).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "system_settings_history",
        sa.Column("reason", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("system_settings_history", "reason")
