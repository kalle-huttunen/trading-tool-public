"""fx_service — get_fx_rate + convert_to roundtrip."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tradingtool.models import FxRateDaily as _FxRow
from tradingtool.services.fx_service import convert_to, get_fx_rate


async def _seed_rate(
    session: AsyncSession,
    base: str,
    quote: str,
    asof: date,
    rate: str,
) -> None:
    session.add(_FxRow(base_ccy=base, quote_ccy=quote, asof=asof, rate=Decimal(rate)))
    await session.flush()


@pytest.mark.integration
async def test_get_fx_rate_returns_latest_le_asof(
    db_session: AsyncSession,
) -> None:
    await _seed_rate(db_session, "EUR", "USD", date(2026, 5, 1), "1.08")
    await _seed_rate(db_session, "EUR", "USD", date(2026, 5, 15), "1.10")
    r = await get_fx_rate(session=db_session, base="EUR", quote="USD", asof=date(2026, 5, 10))
    assert r == Decimal("1.08")


@pytest.mark.integration
async def test_get_fx_rate_inverts_when_only_other_direction_seeded(
    db_session: AsyncSession,
) -> None:
    await _seed_rate(db_session, "EUR", "USD", date(2026, 5, 15), "1.10")
    r = await get_fx_rate(session=db_session, base="USD", quote="EUR", asof=date(2026, 5, 15))
    assert r is not None
    assert abs(float(r) - (1 / 1.10)) < 1e-9


@pytest.mark.integration
async def test_get_fx_rate_returns_none_when_unavailable(
    db_session: AsyncSession,
) -> None:
    r = await get_fx_rate(session=db_session, base="JPY", quote="EUR", asof=date(2026, 5, 15))
    assert r is None


@pytest.mark.integration
async def test_convert_to_passes_through_when_same_ccy(
    db_session: AsyncSession,
) -> None:
    amount, ok = await convert_to(
        session=db_session,
        amount=Decimal("100"),
        from_ccy="EUR",
        to_ccy="EUR",
    )
    assert amount == Decimal("100")
    assert ok is True


@pytest.mark.integration
async def test_convert_to_falls_back_when_no_rate(
    db_session: AsyncSession,
) -> None:
    amount, ok = await convert_to(
        session=db_session,
        amount=Decimal("100"),
        from_ccy="JPY",
        to_ccy="EUR",
    )
    assert amount == Decimal("100")
    assert ok is False
