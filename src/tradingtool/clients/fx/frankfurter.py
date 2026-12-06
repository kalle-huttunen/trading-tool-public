"""Frankfurter FX rate client (ECB reference rates, no key required).

API: https://api.frankfurter.app — daily ECB reference rates from 1999-01-04.
Public domain, no auth, modest rate limits. Suitable for v1 portfolio rollups;
production use across many strategies should pin a paid provider with SLAs.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict


class FxQuote(BaseModel):
    model_config = ConfigDict(frozen=True)

    base_ccy: str
    quote_ccy: str
    asof: date
    rate: Decimal


class FrankfurterClient:
    """Thin wrapper around Frankfurter's `/latest` + `/{date}` endpoints.

    No retries — caller wraps with tenacity if needed. Times out after 10s.
    """

    def __init__(
        self, *, base_url: str = "https://api.frankfurter.app", timeout: float = 10.0
    ) -> None:
        self._client = httpx.AsyncClient(base_url=base_url, timeout=timeout)

    async def close(self) -> None:
        await self._client.aclose()

    async def latest(self, *, base: str, quotes: list[str]) -> list[FxQuote]:
        """Latest available rates from `base` to each ccy in `quotes`."""
        return await self._fetch(path="/latest", base=base, quotes=quotes)

    async def on_date(self, *, asof: date, base: str, quotes: list[str]) -> list[FxQuote]:
        """Rates as of a specific date (TARGET trading day or nearest prior)."""
        return await self._fetch(path=f"/{asof.isoformat()}", base=base, quotes=quotes)

    async def _fetch(self, *, path: str, base: str, quotes: list[str]) -> list[FxQuote]:
        params = {"from": base, "to": ",".join(quotes)}
        r = await self._client.get(path, params=params)
        r.raise_for_status()
        body: dict[str, Any] = r.json()
        asof = date.fromisoformat(body["date"])
        rates: dict[str, float] = body.get("rates", {})
        return [
            FxQuote(
                base_ccy=base,
                quote_ccy=quote,
                asof=asof,
                rate=Decimal(str(rates[quote])),
            )
            for quote in quotes
            if quote in rates
        ]
