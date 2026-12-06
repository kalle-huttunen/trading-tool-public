from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import TIMESTAMP, BigInteger, ForeignKey, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tradingtool.models.base import Base


class StrategyPromotionLog(Base):
    __tablename__ = "strategy_promotion_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    strategy_name: Mapped[str] = mapped_column(
        String(128), ForeignKey("strategies.name"), nullable=False
    )
    from_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    to_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    capital: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    capital_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    criteria_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    performed_by: Mapped[str] = mapped_column(String(128), nullable=False)
    at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
