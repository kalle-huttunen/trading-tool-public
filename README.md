# Trading Tool

Systematic trading platform for US equities and ETFs via Alpaca. Strategies emit pure `Signal` intent objects so backtesting, paper trading, and live execution run through one shared order-sizing and risk pipeline, gated by an evidence-based paper-to-live promotion workflow and continuous live-versus-paper-twin drift monitoring.

Status: reference snapshot, not deployed.

## Views

<p>
  <img src="docs/screenshots/dashboard.png" alt="Portfolio dashboard with equity curve and strategy sparklines" width="100%" />
</p>
<p>
  <img src="docs/screenshots/strategy-detail.png" alt="Strategy detail with live and paper-twin equity overlay" width="49%" />
  <img src="docs/screenshots/backtest.png" alt="Backtest runs and multi-strategy equity comparison" width="49%" />
</p>

## Architecture and safety controls

Full subsystem details live in [docs/architecture.md](docs/architecture.md), the per-module cards under `docs/cards/`, and [docs/configuration.md](docs/configuration.md):

- Shared signal-to-order pipeline (`src/tradingtool/services/execution_engine.py` and `risk_service.py`): strategies produce `Signal` allocations without touching broker clients; position caps, gross exposure limits, per-strategy cash ledgers, and 24-hour breaking-news ticker quarantines apply consistently across backtest and execution ticks.
- Evidence-based promotion gate (`promotion_service.py`): strategies start in `paper` mode and promote to `live` only when minimum paper days, Sharpe, drawdown, and trade-count criteria pass, atomically spawning a `_paper_twin` shadow strategy to track live-versus-paper fill and P&L drift (`drift_monitor.py`).
- Multi-layer kill switches: `LIVE_TRADING_ENABLED=false` disables live order submission by default; daily EOD snapshots auto-halt a strategy on `max_daily_loss_pct` breach and engage the system-wide live kill switch if aggregate live drawdown exceeds `SYSTEM_MAX_LIVE_DRAWDOWN`.
- Realtime UI updates (`realtime_bus.py`): PostgreSQL `LISTEN/NOTIFY` events stream over SSE (`GET /events`) to invalidate React Query caches across tabs within a second of state changes.

## Included reference strategies

Four textbook ETF strategies sit under `src/tradingtool/strategies/` on top of `BaseStrategy`:

- `dual_momentum_weekly`: Antonacci relative and absolute momentum across `SPY`, `EFA`, and `AGG`/`SHY`.
- `defensive_regime_daily`: daily `SPY` 200-day SMA regime filter rotating into `TLT` below trend.
- `rsi2_mean_reversion_daily`: Connors 2-period RSI pullback entries on `SPY` above its 200-day SMA.
- `sector_rotation_monthly`: monthly top-3 equal-weight rotation across 11 SPDR US sector ETFs by 3-month return.

## Tech stack

- Python 3.12, FastAPI, SQLAlchemy 2 (async), Alembic, APScheduler, pandas, and NumPy on the backend
- PostgreSQL 16 for market bars, per-strategy cash ledgers, backtest runs, audit history, and `LISTEN/NOTIFY` SSE events
- React 19, TypeScript, Tailwind CSS, TanStack Query, and Recharts on the frontend
- Pytest (unit and PostgreSQL integration suites), Vitest, and Playwright for automated testing

## Quick start

```bash
# 1. Clone and configure local environment
git clone https://github.com/kalle-huttunen/trading-tool-public
cd trading-tool-public
cp .env.example .env

# 2. Start PostgreSQL and backend, run migrations, and seed US market
make up
make migrate
make seed
make onboard-strategies

# 3. Run backend and frontend checks locally
uv venv --python 3.12
uv pip install -e '.[dev]'
.venv/bin/ruff check .
.venv/bin/pytest -q

cd frontend
npm ci
npm test
npm run dev
```

## Disclaimer

Personal engineering project published for reference only. Nothing in this repository constitutes financial, investment, or trading advice, and the software is provided without warranty of any kind. Live order submission is disabled by default (`LIVE_TRADING_ENABLED=false`).

## How it was built

Built with Claude Code as the coding agent, working to architecture specs, risk-gate invariants, subsystem cards, and code reviews I wrote and approved.

## This repository

This is a snapshot of a private working repository, published without its commit history. Internal planning files are left out.

## Licence

All rights reserved. The code is published for viewing only; see `LICENSE`.
