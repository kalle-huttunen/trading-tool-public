from pydantic import BaseModel, ConfigDict


class Market(BaseModel):
    """Market reference data — what exchange, what timezone, what currency, what calendar, what broker.

    See the design spec (not published) Section 6.1.
    """

    model_config = ConfigDict(frozen=True)

    code: str
    timezone: str
    currency: str
    calendar: str
    broker_binding: str
