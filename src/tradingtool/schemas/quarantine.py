"""Quarantine value objects — wire shape for the /quarantines endpoint
and internal callers that prefer the frozen DTO over the SA row."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class TickerQuarantine(BaseModel):
    """A single active per-(strategy, ticker) quarantine."""

    model_config = ConfigDict(frozen=True)

    id: int
    strategy_name: str
    ticker: str
    started_at: datetime
    expires_at: datetime
    source: Literal["news", "operator"]
    reason: str
    news_event_id: UUID | None = None


class QuarantineListResponse(BaseModel):
    """List wrapper for `GET /strategies/{name}/quarantines`."""

    model_config = ConfigDict(frozen=True)

    items: list[TickerQuarantine]
