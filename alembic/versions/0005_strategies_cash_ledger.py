"""Add cash_balance + cash_anchor_at to strategies (the cash ledger).

cash_balance is the per-strategy cash ledger. Starts at 0; initialized
to capital_allocated by the onboarding script (paper) and the promotion
service (live + paper twin). Mutated atomically on every fill by
cash_ledger_service.apply_fill_to_cash.

cash_anchor_at marks when the current balance was anchored. The daily
reconciliation job sums fills since this timestamp to verify the ledger
hasn't drifted. NULL on existing rows means "never initialized" — the
execution engine refuses to operate a strategy in that state (see
Task 11's _compute_equity raise).

Revision ID: 0005
Revises: 0004
Create Date: 2026-05-17
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "strategies",
        sa.Column(
            "cash_balance",
            sa.Numeric(18, 4),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "strategies",
        sa.Column(
            "cash_anchor_at",
            sa.TIMESTAMP(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("strategies", "cash_anchor_at")
    op.drop_column("strategies", "cash_balance")
