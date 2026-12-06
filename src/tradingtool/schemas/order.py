from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

OrderSide = Literal["buy", "sell"]
OrderType = Literal["market", "limit"]
OrderStatus = Literal["submitting", "open", "filled", "partial", "cancelled", "rejected", "failed"]


class Order(BaseModel):
    """An instruction sent to a broker.

    Mode is propagated from the parent strategy ('paper' or 'live').
    """

    model_config = ConfigDict()

    id: int | None = None
    strategy_name: str
    market_code: str
    mode: Literal["paper", "live"]
    broker_order_id: str | None = None
    ticker: str
    side: OrderSide
    qty: Annotated[Decimal, Field(gt=0)]
    order_type: OrderType
    limit_price: Decimal | None = None
    status: OrderStatus
    rejection_reason: str | None = None
    submitted_at: datetime | None = None
    filled_at: datetime | None = None
