"""Per-market authoritative ticker list + audit log.

`market_universe` is the source of truth for what the ingest job
pulls bars for and what strategies may declare in their `universe`
class attribute. Per-row metadata captures who added each ticker
and when; per-action history captures every add/remove.
"""

from datetime import datetime
from typing import Literal

from sqlalchemy import TIMESTAMP, BigInteger, CheckConstraint, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from tradingtool.models.base import Base


class MarketUniverse(Base):
    __tablename__ = "market_universe"

    market_code: Mapped[str] = mapped_column(
        String(16),
        ForeignKey("markets.code", ondelete="CASCADE"),
        primary_key=True,
    )
    ticker: Mapped[str] = mapped_column(String(32), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)


class MarketUniverseHistory(Base):
    __tablename__ = "market_universe_history"
    __table_args__ = (
        CheckConstraint(
            "action IN ('add', 'remove')",
            name="ck_market_universe_history_action",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    market_code: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    ticker: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[Literal["add", "remove"]] = mapped_column(String(8), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
    changed_by: Mapped[str] = mapped_column(String(128), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
