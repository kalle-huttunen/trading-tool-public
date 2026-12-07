"""Promotion Center value objects."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from tradingtool.schemas.strategies import StrategyCriteriaResponse


class PromotionCandidate(BaseModel):
    """One paper strategy with current evaluation + recent paper P&L."""

    model_config = ConfigDict(frozen=True)

    name: str
    markets: list[str]
    capital_allocated: Decimal
    capital_currency: str
    pnl_30d: Decimal | None
    pnl_all_time: Decimal | None
    criteria: StrategyCriteriaResponse


class PromoteRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    capital_eur: Decimal
    by: str
    force: bool = False


class DemoteRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    by: str
    reason: str
    close_positions: bool = False


class DemoteResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    positions_closed: int


class PromotionLogEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    strategy_name: str
    from_mode: str
    to_mode: str
    capital: Decimal
    capital_currency: str
    performed_by: str
    at: datetime
