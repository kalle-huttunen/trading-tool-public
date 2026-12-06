"""evaluate_promotion_criteria — per-criterion pass/fail."""

from datetime import date

from tradingtool.services.promotion_service import (
    CriteriaEvaluation,
    CriterionResult,
    _evaluate_max_drawdown,
    _evaluate_paper_days,
    _evaluate_sharpe,
)
from tradingtool.strategies.base import PromotionCriteria


def test_criterion_result_distinguishes_pass_fail_and_not_evaluable() -> None:
    r_pass = CriterionResult(
        name="min_paper_days",
        threshold=90,
        actual=100,
        passed=True,
    )
    assert r_pass.passed
    assert r_pass.actual == 100

    r_fail = CriterionResult(
        name="min_paper_days",
        threshold=90,
        actual=50,
        passed=False,
    )
    assert not r_fail.passed

    r_unknown = CriterionResult(
        name="min_signal_match",
        threshold=0.95,
        actual=None,
        passed=False,
        reason="no backtest run found",
    )
    assert not r_unknown.passed
    assert r_unknown.reason == "no backtest run found"


def test_criteria_evaluation_overall_pass_requires_every_criterion() -> None:
    e = CriteriaEvaluation(
        strategy_name="t",
        evaluated_at_asof=date(2025, 7, 4),
        criteria=[
            CriterionResult(name="min_paper_days", threshold=90, actual=100, passed=True),
            CriterionResult(name="min_sharpe", threshold=1.0, actual=1.5, passed=True),
            CriterionResult(name="max_drawdown", threshold=0.15, actual=-0.05, passed=True),
            CriterionResult(name="min_signal_match", threshold=0.95, actual=0.98, passed=True),
            CriterionResult(
                name="max_paper_vs_backtest_pnl_drift", threshold=0.20, actual=0.05, passed=True
            ),
        ],
    )
    assert e.all_passed
    e_with_fail = CriteriaEvaluation(
        strategy_name="t",
        evaluated_at_asof=date(2025, 7, 4),
        criteria=[
            CriterionResult(name="min_paper_days", threshold=90, actual=50, passed=False),
            CriterionResult(name="min_sharpe", threshold=1.0, actual=1.5, passed=True),
        ],
    )
    assert not e_with_fail.all_passed


def test_evaluate_paper_days_passes_when_count_meets_threshold() -> None:
    crit = PromotionCriteria(min_paper_days=90)
    result = _evaluate_paper_days(actual_days=100, criteria=crit)
    assert result.passed
    assert result.actual == 100
    assert result.threshold == 90


def test_evaluate_paper_days_fails_when_short() -> None:
    crit = PromotionCriteria(min_paper_days=90)
    result = _evaluate_paper_days(actual_days=50, criteria=crit)
    assert not result.passed
    assert result.actual == 50


def test_evaluate_sharpe_passes_when_meets_threshold() -> None:
    crit = PromotionCriteria(min_sharpe=1.0)
    result = _evaluate_sharpe(actual_sharpe=1.5, criteria=crit)
    assert result.passed
    assert result.actual == 1.5


def test_evaluate_sharpe_not_evaluable_when_zero_data() -> None:
    crit = PromotionCriteria(min_sharpe=1.0)
    result = _evaluate_sharpe(actual_sharpe=None, criteria=crit)
    assert not result.passed
    assert result.actual is None


def test_evaluate_max_drawdown_passes_when_abs_under_cap() -> None:
    crit = PromotionCriteria(max_drawdown=0.15)
    result = _evaluate_max_drawdown(actual_drawdown=-0.10, criteria=crit)
    assert result.passed


def test_evaluate_max_drawdown_fails_when_deeper_than_cap() -> None:
    crit = PromotionCriteria(max_drawdown=0.15)
    result = _evaluate_max_drawdown(actual_drawdown=-0.25, criteria=crit)
    assert not result.passed
    assert result.actual == -0.25
