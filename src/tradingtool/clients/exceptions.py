# ruff: noqa: N818 -- state-descriptive names ("BrokerUnavailable", "OrderRejected",
# "MarketDataNotFound") read more clearly than the generic *Error suffix. All
# subclass BrokerError, so `except BrokerError` already captures the kinship.
"""Broker exception hierarchy.

A single base (`BrokerError`) so callers can do `except BrokerError` and
catch everything that originated from a broker call. Subclasses split by
retriability so tenacity + alerting can branch without string-matching:

- Retriable (transient): RateLimitError, BrokerUnavailable
- Terminal (don't retry): AuthError, OrderRejected, MarketDataNotFound, NotFoundError

Every concrete `BaseBroker` implementation MUST raise these (or BrokerError
itself) for failures; never bare RuntimeError / ValueError / httpx errors.
"""


class BrokerError(Exception):
    """Base class for every broker-originating failure."""


class AuthError(BrokerError):
    """Authentication / authorization failed (401, 403). NOT retriable —
    credentials are wrong, retrying will only burn 429-budget."""


class RateLimitError(BrokerError):
    """Broker returned 429. Retriable with exponential backoff."""


class BrokerUnavailable(BrokerError):
    """Transient broker-side failure (5xx, connection reset, read timeout).
    Retriable with exponential backoff."""


class OrderRejected(BrokerError):
    """Broker accepted the request but refused the order (insufficient
    buying power, halt, PDT rule, bad symbol, etc.). NOT retriable — the
    same request will fail again."""


class MarketDataNotFound(BrokerError):
    """Requested symbol / date range returned no bars. NOT retriable —
    the data isn't there. Used as a *positive* signal (e.g., the symbol
    was delisted), not just a soft 404."""


class NotFoundError(BrokerError):
    """Broker returned 404 for a resource lookup (e.g., symbol not in
    the broker's asset universe). NOT retriable — the resource doesn't
    exist. Distinct from MarketDataNotFound, which is about bars for a
    known symbol returning empty."""
