from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import TIMESTAMP, Date, ForeignKey, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tradingtool.models.base import Base


class DailySnapshot(Base):
    __tablename__ = "daily_snapshots"

    strategy_name: Mapped[str] = mapped_column(
        String(128), ForeignKey("strategies.name"), primary_key=True
    )
    market_code: Mapped[str] = mapped_column(
        String(16), ForeignKey("markets.code"), primary_key=True
    )
    mode: Mapped[str] = mapped_column(String(16), primary_key=True)
    asof: Mapped[date] = mapped_column(Date, primary_key=True)
    equity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    cash: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    pnl_day: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    pnl_cumulative: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    drawdown: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    positions_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
