from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import TIMESTAMP, BigInteger, Date, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from tradingtool.models.base import Base


class MarketDataDaily(Base):
    __tablename__ = "market_data_daily"

    market_code: Mapped[str] = mapped_column(
        String(16), ForeignKey("markets.code"), primary_key=True
    )
    ticker: Mapped[str] = mapped_column(String(32), primary_key=True)
    asof: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    volume: Mapped[int] = mapped_column(BigInteger, nullable=False)
    dividend: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, server_default="0")
    split_coef: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, server_default="1")
    ingested_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
