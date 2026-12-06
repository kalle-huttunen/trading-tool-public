"""initial schema: all 13 tables

Revision ID: 0001
Revises:
Create Date: 2026-05-15

Tables (per the design spec (not published)):
  Domain (11):
    markets, strategies, strategy_promotion_log,
    signals, orders, fills, positions,
    daily_snapshots, market_data_daily, fx_rates_daily, backtest_runs
  System (2):
    system_settings, system_settings_history
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "markets",
        sa.Column("code", sa.String(16), primary_key=True),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("calendar", sa.String(32), nullable=False),
        sa.Column("broker_binding", sa.String(32), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "strategies",
        sa.Column("name", sa.String(128), primary_key=True),
        sa.Column("markets", postgresql.ARRAY(sa.String(16)), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False, server_default="paper"),
        sa.Column("status", sa.String(16), nullable=False, server_default="enabled"),
        sa.Column("capital_allocated", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("capital_currency", sa.String(8), nullable=False, server_default="EUR"),
        sa.Column("config", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("promotion_criteria", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("mode IN ('paper', 'live')", name="ck_strategies_mode"),
        sa.CheckConstraint("status IN ('enabled', 'halted')", name="ck_strategies_status"),
    )

    op.create_table(
        "strategy_promotion_log",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "strategy_name", sa.String(128), sa.ForeignKey("strategies.name"), nullable=False
        ),
        sa.Column("from_mode", sa.String(16), nullable=False),
        sa.Column("to_mode", sa.String(16), nullable=False),
        sa.Column("capital", sa.Numeric(18, 4), nullable=False),
        sa.Column("capital_currency", sa.String(8), nullable=False),
        sa.Column("criteria_snapshot", postgresql.JSONB, nullable=False),
        sa.Column("performed_by", sa.String(128), nullable=False),
        sa.Column("at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_promotion_log_strategy", "strategy_promotion_log", ["strategy_name"])

    op.create_table(
        "signals",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "strategy_name", sa.String(128), sa.ForeignKey("strategies.name"), nullable=False
        ),
        sa.Column("market_code", sa.String(16), sa.ForeignKey("markets.code"), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("asof", sa.Date, nullable=False),
        sa.Column("signal_type", sa.String(32), nullable=False),
        sa.Column("ticker", sa.String(32), nullable=False),
        sa.Column("target", sa.Numeric(18, 6), nullable=True),
        sa.Column("raw", postgresql.JSONB, nullable=False),
        sa.Column(
            "emitted_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "signal_type IN ('target_weight', 'target_shares', 'exit')",
            name="ck_signals_type",
        ),
    )
    op.create_index("ix_signals_strategy_asof", "signals", ["strategy_name", "asof"])

    op.create_table(
        "orders",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "strategy_name", sa.String(128), sa.ForeignKey("strategies.name"), nullable=False
        ),
        sa.Column("market_code", sa.String(16), sa.ForeignKey("markets.code"), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("broker_order_id", sa.String(128), nullable=True),
        sa.Column("ticker", sa.String(32), nullable=False),
        sa.Column("side", sa.String(8), nullable=False),
        sa.Column("qty", sa.Numeric(18, 6), nullable=False),
        sa.Column("order_type", sa.String(16), nullable=False),
        sa.Column("limit_price", sa.Numeric(18, 6), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="submitting"),
        sa.Column("rejection_reason", sa.String(512), nullable=True),
        sa.Column("submitted_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("filled_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("side IN ('buy', 'sell')", name="ck_orders_side"),
        sa.CheckConstraint("order_type IN ('market', 'limit')", name="ck_orders_type"),
        sa.CheckConstraint(
            "status IN ('submitting', 'open', 'filled', 'partial', 'cancelled', 'rejected', 'failed')",
            name="ck_orders_status",
        ),
    )
    op.create_index("ix_orders_strategy", "orders", ["strategy_name"])
    op.create_index("ix_orders_broker_id", "orders", ["broker_order_id"])

    op.create_table(
        "fills",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("order_id", sa.BigInteger, sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("qty", sa.Numeric(18, 6), nullable=False),
        sa.Column("price", sa.Numeric(18, 6), nullable=False),
        sa.Column("fee", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("filled_at", sa.TIMESTAMP(timezone=True), nullable=False),
    )
    op.create_index("ix_fills_order", "fills", ["order_id"])

    op.create_table(
        "positions",
        sa.Column(
            "strategy_name", sa.String(128), sa.ForeignKey("strategies.name"), primary_key=True
        ),
        sa.Column("market_code", sa.String(16), sa.ForeignKey("markets.code"), primary_key=True),
        sa.Column("mode", sa.String(16), primary_key=True),
        sa.Column("ticker", sa.String(32), primary_key=True),
        sa.Column("qty", sa.Numeric(18, 6), nullable=False),
        sa.Column("avg_cost", sa.Numeric(18, 6), nullable=False),
        sa.Column("last_price", sa.Numeric(18, 6), nullable=True),
        sa.Column("market_value", sa.Numeric(18, 6), nullable=True),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column(
            "updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    op.create_table(
        "daily_snapshots",
        sa.Column(
            "strategy_name", sa.String(128), sa.ForeignKey("strategies.name"), primary_key=True
        ),
        sa.Column("market_code", sa.String(16), sa.ForeignKey("markets.code"), primary_key=True),
        sa.Column("mode", sa.String(16), primary_key=True),
        sa.Column("asof", sa.Date, primary_key=True),
        sa.Column("equity", sa.Numeric(18, 4), nullable=False),
        sa.Column("cash", sa.Numeric(18, 4), nullable=False),
        sa.Column("pnl_day", sa.Numeric(18, 4), nullable=False),
        sa.Column("pnl_cumulative", sa.Numeric(18, 4), nullable=False),
        sa.Column("drawdown", sa.Numeric(8, 6), nullable=False),
        sa.Column("positions_snapshot", postgresql.JSONB, nullable=False),
        sa.Column(
            "computed_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    op.create_table(
        "market_data_daily",
        sa.Column("market_code", sa.String(16), sa.ForeignKey("markets.code"), primary_key=True),
        sa.Column("ticker", sa.String(32), primary_key=True),
        sa.Column("asof", sa.Date, primary_key=True),
        sa.Column("open", sa.Numeric(18, 6), nullable=False),
        sa.Column("high", sa.Numeric(18, 6), nullable=False),
        sa.Column("low", sa.Numeric(18, 6), nullable=False),
        sa.Column("close", sa.Numeric(18, 6), nullable=False),
        sa.Column("volume", sa.BigInteger, nullable=False),
        sa.Column("dividend", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("split_coef", sa.Numeric(18, 6), nullable=False, server_default="1"),
        sa.Column(
            "ingested_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_market_data_ticker_asof", "market_data_daily", ["ticker", "asof"])

    op.create_table(
        "fx_rates_daily",
        sa.Column("base_ccy", sa.String(8), primary_key=True),
        sa.Column("quote_ccy", sa.String(8), primary_key=True),
        sa.Column("asof", sa.Date, primary_key=True),
        sa.Column("rate", sa.Numeric(18, 8), nullable=False),
        sa.Column(
            "ingested_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    op.create_table(
        "backtest_runs",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("strategy_name", sa.String(128), nullable=False),
        sa.Column("config_hash", sa.String(64), nullable=False),
        sa.Column("start_date", sa.Date, nullable=False),
        sa.Column("end_date", sa.Date, nullable=False),
        sa.Column("initial_equity", sa.Numeric(18, 4), nullable=False),
        sa.Column("equity_curve", postgresql.JSONB, nullable=False),
        sa.Column("summary", postgresql.JSONB, nullable=False),
        sa.Column(
            "run_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_backtest_strategy", "backtest_runs", ["strategy_name"])

    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(128), primary_key=True),
        sa.Column("value", postgresql.JSONB, nullable=False),
        sa.Column(
            "updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("updated_by", sa.String(128), nullable=False),
    )

    op.create_table(
        "system_settings_history",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("key", sa.String(128), nullable=False),
        sa.Column("old_value", postgresql.JSONB, nullable=True),
        sa.Column("new_value", postgresql.JSONB, nullable=False),
        sa.Column(
            "changed_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("changed_by", sa.String(128), nullable=False),
    )
    op.create_index("ix_settings_history_key", "system_settings_history", ["key"])


def downgrade() -> None:
    op.drop_index("ix_settings_history_key", "system_settings_history")
    op.drop_table("system_settings_history")
    op.drop_table("system_settings")
    op.drop_index("ix_backtest_strategy", "backtest_runs")
    op.drop_table("backtest_runs")
    op.drop_table("fx_rates_daily")
    op.drop_index("ix_market_data_ticker_asof", "market_data_daily")
    op.drop_table("market_data_daily")
    op.drop_table("daily_snapshots")
    op.drop_table("positions")
    op.drop_index("ix_fills_order", "fills")
    op.drop_table("fills")
    op.drop_index("ix_orders_broker_id", "orders")
    op.drop_index("ix_orders_strategy", "orders")
    op.drop_table("orders")
    op.drop_index("ix_signals_strategy_asof", "signals")
    op.drop_table("signals")
    op.drop_index("ix_promotion_log_strategy", "strategy_promotion_log")
    op.drop_table("strategy_promotion_log")
    op.drop_table("strategies")
    op.drop_table("markets")
