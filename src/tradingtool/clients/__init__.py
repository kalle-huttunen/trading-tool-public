"""External clients (brokers + market data). Public surface is the
exception hierarchy + the concrete clients re-exported in subpackages."""

from tradingtool.clients.exceptions import (
    AuthError,
    BrokerError,
    BrokerUnavailable,
    MarketDataNotFound,
    OrderRejected,
    RateLimitError,
)

__all__ = [
    "AuthError",
    "BrokerError",
    "BrokerUnavailable",
    "MarketDataNotFound",
    "OrderRejected",
    "RateLimitError",
]
