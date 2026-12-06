"""Broker exception hierarchy — verifies that retriable vs terminal classes
are distinguishable by `isinstance` (which is what tenacity + alerting use)."""

from tradingtool.clients.exceptions import (
    AuthError,
    BrokerError,
    BrokerUnavailable,
    MarketDataNotFound,
    OrderRejected,
    RateLimitError,
)


def test_all_concrete_errors_inherit_from_broker_error() -> None:
    """A single `except BrokerError` in the execution engine must catch every
    broker-originating failure."""
    for cls in (
        AuthError,
        RateLimitError,
        BrokerUnavailable,
        OrderRejected,
        MarketDataNotFound,
    ):
        assert issubclass(cls, BrokerError)


def test_rate_limit_and_unavailable_are_retriable_kinds() -> None:
    """Distinguishability test — retriable kinds form a distinct branch from
    auth/order-reject which must never be retried."""
    retriable: tuple[type[BrokerError], ...] = (RateLimitError, BrokerUnavailable)
    terminal: tuple[type[BrokerError], ...] = (AuthError, OrderRejected, MarketDataNotFound)
    for r in retriable:
        for t in terminal:
            assert not issubclass(r, t), f"{r.__name__} must not inherit from {t.__name__}"
            assert not issubclass(t, r), f"{t.__name__} must not inherit from {r.__name__}"


def test_exception_carries_message_and_str() -> None:
    """Exception messages must round-trip through str() so log lines are useful."""
    err = RateLimitError("429: Too Many Requests")
    assert "429" in str(err)
    assert isinstance(err, BrokerError)
