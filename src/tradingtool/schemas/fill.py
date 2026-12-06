from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class Fill(BaseModel):
    """An execution event from a broker — partial or full fulfillment of an order."""

    model_config = ConfigDict()

    id: int | None = None
    order_id: int
    qty: Decimal
    price: Decimal
    fee: Decimal
    currency: str
    filled_at: datetime
