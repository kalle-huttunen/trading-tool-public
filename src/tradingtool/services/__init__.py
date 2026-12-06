"""Brain pillar — orchestration services.

Plans 2–7 fill in: market data ingest (Plan 2), strategy onboarding (Plan 3),
backtest engine (Plan 4), execution engine (Plan 5), scheduler (Plan 6),
promotion service (Plan 7), drift monitor (Plan 7).
"""

from tradingtool.services.backtest import run_backtest, save_backtest_result
from tradingtool.services.execution_engine import execute_strategy_tick
from tradingtool.services.market_data_service import ingest_market_data
from tradingtool.services.scheduler import make_scheduler, register_all_jobs
from tradingtool.services.strategy_onboarding import ensure_strategy_rows

__all__ = [
    "ensure_strategy_rows",
    "execute_strategy_tick",
    "ingest_market_data",
    "make_scheduler",
    "register_all_jobs",
    "run_backtest",
    "save_backtest_result",
]
