from datetime import datetime
from decimal import Decimal

from sqlalchemy import TIMESTAMP, BigInteger, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from tradingtool.models.base import Base


class Fill(Base):
    __tablename__ = "fills"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("orders.id"), nullable=False)
    qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, server_default="0")
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    filled_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    broker_fill_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
