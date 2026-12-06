"""Unit tests for AlpacaBroker.get_asset.

Mocks the underlying _trading.get layer so we don't hit Alpaca. Verifies
the parsing path + the not-found path + the auth-error path.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from tradingtool.clients.brokers.alpaca import AlpacaBroker
from tradingtool.clients.brokers.base import BrokerAsset
from tradingtool.clients.exceptions import AuthError, NotFoundError
from tradingtool.settings import get_settings


async def _broker() -> AlpacaBroker:
    return AlpacaBroker(mode="paper", settings=get_settings())


async def test_get_asset_returns_parsed_asset_on_200() -> None:
    broker = await _broker()
    fake_body = {
        "id": "abc",
        "class": "us_equity",
        "exchange": "ARCA",
        "symbol": "SPY",
        "status": "active",
        "tradable": True,
        "name": "SPDR S&P 500",
    }
    with patch.object(broker._trading, "get", new=AsyncMock(return_value=fake_body)):
        asset = await broker.get_asset("SPY")
    assert asset == BrokerAsset(
        symbol="SPY",
        asset_class="us_equity",
        exchange="ARCA",
        status="active",
        tradable=True,
    )
    await broker.close()


async def test_get_asset_returns_none_on_404() -> None:
    broker = await _broker()
    with patch.object(
        broker._trading, "get", new=AsyncMock(side_effect=NotFoundError("404 not found"))
    ):
        asset = await broker.get_asset("NOPE")
    assert asset is None
    await broker.close()


async def test_get_asset_propagates_auth_error() -> None:
    broker = await _broker()
    with (
        patch.object(broker._trading, "get", new=AsyncMock(side_effect=AuthError("401"))),
        pytest.raises(AuthError),
    ):
        await broker.get_asset("SPY")
    await broker.close()


async def test_get_asset_uppercases_symbol() -> None:
    """Lowercase input should be normalized to uppercase before hitting the API."""
    broker = await _broker()
    fake_body = {
        "id": "abc",
        "class": "us_equity",
        "exchange": "ARCA",
        "symbol": "SPY",
        "status": "active",
        "tradable": True,
    }
    mock_get = AsyncMock(return_value=fake_body)
    with patch.object(broker._trading, "get", new=mock_get):
        await broker.get_asset("spy")
    mock_get.assert_called_once_with("/v2/assets/SPY")
    await broker.close()
