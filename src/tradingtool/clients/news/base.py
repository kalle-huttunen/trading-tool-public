"""NewsClient Protocol — forward-compatibility seam.

v1 ships AlpacaNewsClient only. Adding a second provider (Polygon,
Benzinga, NewsAPI) means writing a class that satisfies this
Protocol; the news_ingest_service consumes it duck-typed.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from tradingtool.schemas.news import NewsEvent


class NewsClient(Protocol):
    """Minimal contract — fetch events updated since a timestamp."""

    async def fetch_since(
        self,
        *,
        symbols: list[str],
        since: datetime,
        limit: int = 50,
    ) -> list[NewsEvent]:
        """Return events whose `updated_at >= since` and whose tagged
        symbols intersect `symbols`. Implementations dedup nothing —
        the caller is responsible for deduping on `provider_event_id`."""
        ...
