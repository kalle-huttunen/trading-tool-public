"""News clients (provider-pluggable). v1 ships AlpacaNewsClient only."""

from tradingtool.clients.news.alpaca_news import AlpacaNewsClient
from tradingtool.clients.news.base import NewsClient

__all__ = ["AlpacaNewsClient", "NewsClient"]
