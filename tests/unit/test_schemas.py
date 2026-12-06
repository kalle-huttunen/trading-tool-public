from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tradingtool.schemas.fill import Fill
from tradingtool.schemas.market import Market
from tradingtool.schemas.order import Order
from tradingtool.schemas.position import Position
from tradingtool.schemas.signal import Exit, Signal, TargetShares, TargetWeight
from tradingtool.schemas.system import (
    SettingHistoryEntry,
    SettingValue,
    UpdateSettingRequest,
)


def test_market_minimum_fields() -> None:
    m = Market(
        code="US",
        timezone="America/New_York",
        currency="USD",
        calendar="NYSE",
        broker_binding="alpaca",
    )
    assert m.code == "US"


def test_target_weight_in_unit_interval() -> None:
    tw = TargetWeight(ticker="SPY", weight=0.5)
    assert tw.weight == 0.5

    with pytest.raises(ValidationError):
        TargetWeight(ticker="SPY", weight=1.5)
    with pytest.raises(ValidationError):
        TargetWeight(ticker="SPY", weight=-0.1)


def test_target_shares_can_be_negative_for_shorts() -> None:
    ts = TargetShares(ticker="SPY", qty=-10)
    assert ts.qty == -10


def test_exit_signal_minimal() -> None:
    e = Exit(ticker="SPY")
    assert e.ticker == "SPY"


def test_signal_discriminated_union_target_weight() -> None:
    """The Signal type accepts any of the three signal shapes."""
    s: Signal = TargetWeight(ticker="SPY", weight=0.5)
    assert isinstance(s, TargetWeight)


def test_order_rejects_invalid_side() -> None:
    with pytest.raises(ValidationError):
        Order(
            strategy_name="s1",
            market_code="US",
            mode="paper",
            ticker="SPY",
            side="hold",
            qty=Decimal("10"),
            order_type="market",
            status="open",
        )


def test_order_rejects_invalid_status() -> None:
    with pytest.raises(ValidationError):
        Order(
            strategy_name="s1",
            market_code="US",
            mode="paper",
            ticker="SPY",
            side="buy",
            qty=Decimal("10"),
            order_type="market",
            status="halfway",
        )


def test_fill_minimal() -> None:
    f = Fill(
        order_id=1,
        qty=Decimal("100"),
        price=Decimal("420.5"),
        fee=Decimal("0"),
        currency="USD",
        filled_at=datetime(2026, 5, 16, 13, 30, tzinfo=UTC),
    )
    assert f.qty == Decimal("100")


def test_position_minimal() -> None:
    p = Position(
        strategy_name="s1",
        market_code="US",
        mode="paper",
        ticker="SPY",
        qty=Decimal("100"),
        avg_cost=Decimal("420.5"),
        currency="USD",
    )
    assert p.qty == Decimal("100")


# --- Settings write-path schemas (spec 2026-05-16) ---


def test_setting_value_writable_default_false() -> None:
    v = SettingValue(key="frontend_origin", value="http://localhost:5193")
    assert v.writable is False
    assert v.effective_source == "env"


def test_setting_value_writable_true_with_system_settings_source() -> None:
    v = SettingValue(
        key="live_trading_enabled",
        value="true",
        writable=True,
        effective_source="system_settings",
    )
    assert v.writable is True
    assert v.effective_source == "system_settings"


def test_setting_value_rejects_invalid_effective_source() -> None:
    with pytest.raises(ValidationError):
        SettingValue(
            key="x",
            value="y",
            writable=True,
            effective_source="something-else",
        )


def test_update_setting_request_bool_key_accepts_bool() -> None:
    body = UpdateSettingRequest.model_validate(
        {
            "value": True,
            "changed_by": "kalle",
            "reason": "enabling",
        }
    )
    assert body.value is True
    assert body.changed_by == "kalle"
    assert body.reason == "enabling"


def test_update_setting_request_int_key_accepts_int() -> None:
    body = UpdateSettingRequest.model_validate(
        {
            "value": 5,
            "changed_by": "kalle",
            "reason": "bump cap",
        }
    )
    assert body.value == 5


def test_update_setting_request_rejects_empty_changed_by() -> None:
    with pytest.raises(ValidationError):
        UpdateSettingRequest.model_validate(
            {
                "value": True,
                "changed_by": "",
                "reason": "x",
            }
        )


def test_update_setting_request_rejects_oversized_reason() -> None:
    with pytest.raises(ValidationError):
        UpdateSettingRequest.model_validate(
            {
                "value": True,
                "changed_by": "op",
                "reason": "x" * 1025,
            }
        )


def test_setting_value_updated_by_at_default_none() -> None:
    v = SettingValue(
        key="live_trading_enabled", value="true", writable=True, effective_source="system_settings"
    )
    assert v.updated_by is None
    assert v.updated_at is None


def test_setting_history_entry_serializes() -> None:
    e = SettingHistoryEntry(
        id=1,
        key="live_trading_enabled",
        old_value=None,
        new_value={"enabled": True},
        changed_at=datetime(2026, 5, 16, 12, 0, tzinfo=UTC),
        changed_by="op",
        reason="enable",
    )
    dump = e.model_dump()
    assert dump["old_value"] is None
    assert dump["new_value"] == {"enabled": True}
    assert dump["reason"] == "enable"
