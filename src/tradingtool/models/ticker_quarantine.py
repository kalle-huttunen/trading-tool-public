"""SQLAlchemy model for ticker_quarantines — per-ticker news block."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    TIMESTAMP,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from tradingtool.models.base import Base


class TickerQuarantine(Base):
    __tablename__ = "ticker_quarantines"
    __table_args__ = (
        UniqueConstraint("strategy_name", "ticker", name="uq_ticker_quarantines_pair"),
        CheckConstraint(
            "source IN ('news', 'operator')",
            name="ck_ticker_quarantines_source",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    strategy_name: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("strategies.name", ondelete="CASCADE"),
        nullable=False,
    )
    ticker: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    news_event_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("news_events.id", ondelete="SET NULL"),
        nullable=True,
    )

    def __repr__(self) -> str:
        return (
            f"TickerQuarantine(strategy={self.strategy_name!r}, "
            f"ticker={self.ticker!r}, expires={self.expires_at})"
        )
