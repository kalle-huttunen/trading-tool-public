"""System / read-only admin schemas for Universe / Markets / Settings pages."""

from __future__ import annotations

from datetime import date as _date
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class UniverseEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    ticker: str
    last_ingest_at: _date | None
    bar_count: int
    used_by: list[str] = Field(default_factory=list)
    allow_remove: bool = True


class UniverseResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    market: str
    tickers: list[UniverseEntry]


class MarketRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    currency: str
    calendar: str
    timezone: str
    broker_binding: str
    last_ingest_at: _date | None
    last_seen_at: datetime | None
    broker_reachable: bool | None = None
    broker_status: str | None = None
    fx_rate_to_reporting: Decimal | None = None


EffectiveSource = Literal["env", "system_settings"]


class SettingValue(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    value: str
    sensitive: bool = False
    writable: bool = False
    effective_source: EffectiveSource = "env"
    updated_by: str | None = None
    updated_at: datetime | None = None


class SettingsResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    values: list[SettingValue]


# --- Settings write-path schemas (spec 2026-05-16) ---


ChangedBy = Annotated[str, Field(min_length=1, max_length=128)]
Reason = Annotated[str, Field(min_length=1, max_length=1024)]


class UpdateSettingRequest(BaseModel):
    """Body for POST /settings/{key}.

    `value` is intentionally `Any` here so the endpoint can enforce the
    allowlist check (400 not_writable) before doing per-key type validation
    (422).  If Pydantic narrowed `value` to `bool | int` at deserialization
    time, a string value for an unknown key would raise 422 before the
    endpoint ever runs, making the 400 unreachable.
    """

    model_config = ConfigDict(frozen=True)

    value: Any
    changed_by: ChangedBy
    reason: Reason


class SettingHistoryEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    key: str
    old_value: dict[str, Any] | None
    new_value: dict[str, Any]
    changed_at: datetime
    changed_by: str
    reason: str


class UpdateSettingResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    setting: SettingValue
    history_entry: SettingHistoryEntry
    warning: str | None = None


class SettingsHistoryResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    entries: list[SettingHistoryEntry]


# --- Universe write-path schemas (spec 2026-05-16) ---


class AddTickerRequest(BaseModel):
    """Body for POST /universe/{market_code}/tickers."""

    model_config = ConfigDict(frozen=True)

    ticker: str
    changed_by: ChangedBy
    reason: Reason


class RemoveTickerRequest(BaseModel):
    """Body for DELETE /universe/{market_code}/tickers/{ticker}."""

    model_config = ConfigDict(frozen=True)

    changed_by: ChangedBy
    reason: Reason


class UniverseHistoryEntry(BaseModel):
    """One audit row from market_universe_history."""

    model_config = ConfigDict(frozen=True)

    id: int
    market_code: str
    ticker: str
    action: Literal["add", "remove"]
    changed_at: datetime
    changed_by: str
    reason: str


class AddTickerResponse(BaseModel):
    """200 from POST /universe/{market_code}/tickers."""

    model_config = ConfigDict(frozen=True)

    ticker: UniverseEntry
    history_entry: UniverseHistoryEntry


class RemoveTickerResponse(BaseModel):
    """200 from DELETE /universe/{market_code}/tickers/{ticker}."""

    model_config = ConfigDict(frozen=True)

    ticker_removed: str
    history_entry: UniverseHistoryEntry


class UniverseHistoryResponse(BaseModel):
    """Body for GET /universe/{market_code}/history."""

    model_config = ConfigDict(frozen=True)

    entries: list[UniverseHistoryEntry]
