from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import TIMESTAMP, CheckConstraint, Numeric, String, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tradingtool.models.base import Base


class Strategy(Base):
    __tablename__ = "strategies"
    __table_args__ = (
        CheckConstraint("mode IN ('paper', 'live')", name="ck_strategies_mode"),
        CheckConstraint("status IN ('enabled', 'halted')", name="ck_strategies_status"),
    )

    name: Mapped[str] = mapped_column(String(128), primary_key=True)
    markets: Mapped[list[str]] = mapped_column(ARRAY(String(16)), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, server_default="paper")
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="enabled")
    capital_allocated: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, server_default="0"
    )
    capital_currency: Mapped[str] = mapped_column(String(8), nullable=False, server_default="EUR")
    cash_balance: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, server_default="0"
    )
    cash_anchor_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default="{}")
    promotion_criteria: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now(), nullable=False
    )
