"""AlpacaNewsClient — REST poll against Alpaca's News API.

Used by news_ingest_service.ingest_since. The client owns no state beyond
the AlpacaHTTP. Dedup is the caller's responsibility (the
provider_event_id is the unique key — Alpaca may re-emit the same id
when an article is updated).
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from tradingtool.clients._alpaca_http import AlpacaHTTP
from tradingtool.schemas.news import NewsEvent

logger = logging.getLogger(__name__)


class AlpacaNewsClient:
    """Thin REST wrapper around /v1beta1/news.

    Tests inject a pre-built AlpacaHTTP whose transport is mocked. The
    production path constructs the AlpacaHTTP once at startup and shares it.
    """

    NEWS_PATH = "/v1beta1/news"

    def __init__(self, *, http: AlpacaHTTP) -> None:
        self._http = http
        self._owns_http = False

    @classmethod
    def from_settings(cls, settings: Any) -> AlpacaNewsClient:
        """Convenience constructor for the scheduler job: builds an
        owned AlpacaHTTP from settings. Caller must call `await close()`."""
        http = AlpacaHTTP(
            settings.alpaca_data_base_url,
            settings.alpaca_api_key,
            settings.alpaca_api_secret,
        )
        c = cls(http=http)
        c._owns_http = True
        return c

    async def fetch_since(
        self,
        *,
        symbols: list[str],
        since: datetime,
        limit: int = 50,
    ) -> list[NewsEvent]:
        if not symbols:
            return []
        params: dict[str, Any] = {
            "symbols": ",".join(symbols),
            "start": since.isoformat(),
            "limit": str(limit),
            "sort": "DESC",
        }
        data = await self._http.get(self.NEWS_PATH, params=params)
        items = data.get("news", []) if isinstance(data, dict) else []
        events: list[NewsEvent] = []
        for item in items:
            try:
                events.append(_parse_item(item))
            except (KeyError, ValueError) as exc:
                logger.warning(
                    "news_parse_skip id=%s err=%s",
                    item.get("id", "?") if isinstance(item, dict) else "?",
                    exc,
                )
        logger.info("news_fetch_ok symbols=%d returned=%d", len(symbols), len(events))
        return events

    async def close(self) -> None:
        if self._owns_http:
            await self._http.close()


def _parse_item(item: dict[str, Any]) -> NewsEvent:
    """Coerce one Alpaca news payload to NewsEvent. Raises on missing fields."""
    published_raw = item["updated_at"]
    # Alpaca returns RFC 3339 with "Z" — datetime.fromisoformat in py3.11+ accepts it.
    published = datetime.fromisoformat(published_raw.replace("Z", "+00:00"))
    return NewsEvent(
        provider_event_id=str(item["id"]),
        headline=item["headline"],
        summary=item.get("summary", "") or "",
        url=item.get("url", "") or "",
        tickers=list(item.get("symbols", [])),
        published_at=published,
    )
