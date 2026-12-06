"""News-layer value objects — frozen Pydantic models.

`NewsEvent` is the wire shape returned by Alpaca's REST endpoint, after
parsing. It is NOT the SQLAlchemy model — that lives in
`tradingtool.models.news_event`.

`NewsActionResult` is what `news_action_service.apply_actions` returns
per event so the orchestrator can publish SSE events for the halts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

NewsAction = Literal[
    "halt",  # legacy: v1 news layer; kept for audit row read-side
    "quarantine",  # v2: per-ticker quarantine UPSERTed
    "skip_cooldown",  # legacy: pre-v2; v2 never emits this (UPSERT replaces cooldown)
    "skip_already_halted",  # legacy
    "skip_no_overlap",
]


class NewsEvent(BaseModel):
    """Parsed Alpaca news event. Provider-agnostic shape."""

    model_config = ConfigDict(frozen=True)

    provider_event_id: str
    headline: str
    summary: str = ""
    url: str = ""
    tickers: list[str]
    published_at: datetime


class NewsActionResult(BaseModel):
    """Outcome of evaluating one news event against the current strategy
    state. Returned by `news_action_service.apply_actions` so the caller
    (the scheduler job) can publish SSE events for halts."""

    model_config = ConfigDict(frozen=True)

    provider_event_id: str
    action: NewsAction
    strategy_name: str | None = None
    matched_ticker: str | None = None
    reason: str = ""
