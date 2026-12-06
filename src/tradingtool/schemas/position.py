from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Position(BaseModel):
    """Current state of a (strategy, market, mode, ticker) holding.

    Derived from fills + market data; stored for query speed.
    """

    model_config = ConfigDict()

    strategy_name: str
    market_code: str
    mode: Literal["paper", "live"]
    ticker: str
    qty: Decimal
    avg_cost: Decimal
    last_price: Decimal | None = None
    market_value: Decimal | None = None
    currency: str
    updated_at: datetime | None = None
