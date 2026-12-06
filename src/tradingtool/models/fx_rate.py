from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import TIMESTAMP, Date, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from tradingtool.models.base import Base


class FxRateDaily(Base):
    __tablename__ = "fx_rates_daily"

    base_ccy: Mapped[str] = mapped_column(String(8), primary_key=True)
    quote_ccy: Mapped[str] = mapped_column(String(8), primary_key=True)
    asof: Mapped[date] = mapped_column(Date, primary_key=True)
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
