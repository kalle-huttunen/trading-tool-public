.PHONY: up down logs shell migrate revision seed ingest ingest-fx onboard-strategies backtest run-tick scheduler-start promote demote test test-int lint typecheck format check frontend-install frontend-dev frontend-build frontend-test frontend-typecheck frontend-lint

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f app

shell:
	docker compose exec app /bin/bash

migrate:
	docker compose exec app alembic upgrade head

revision:
	@if [ -z "$(MSG)" ]; then echo "Usage: make revision MSG='your message'"; exit 1; fi
	docker compose exec app alembic revision --autogenerate -m "$(MSG)"

seed:
	docker compose exec app python scripts/seed_markets.py

ingest:
	@if [ -z "$(MARKET)" ] || [ -z "$(START)" ] || [ -z "$(END)" ] || [ -z "$(TICKERS)" ]; then \
		echo "Usage: make ingest MARKET=US START=2025-01-01 END=2025-12-31 TICKERS=SPY,QQQ,EFA"; \
		exit 1; \
	fi
	docker compose exec app python scripts/ingest_market_data.py \
		--market $(MARKET) --start $(START) --end $(END) --tickers $(TICKERS) \
		$(if $(MODE),--mode $(MODE),)

onboard-strategies:
	docker compose exec app python scripts/onboard_strategies.py

ingest-fx:
	docker compose exec app python scripts/ingest_fx_rates.py

backtest:
	@if [ -z "$(STRATEGY)" ] || [ -z "$(START)" ] || [ -z "$(END)" ] || [ -z "$(EQUITY)" ]; then \
		echo "Usage: make backtest STRATEGY=dual_momentum_weekly START=2024-01-01 END=2025-01-01 EQUITY=10000"; \
		exit 1; \
	fi
	docker compose exec app python scripts/run_backtest.py \
		--strategy $(STRATEGY) --start $(START) --end $(END) --equity $(EQUITY) \
		$(if $(SLIPPAGE_BPS),--slippage-bps $(SLIPPAGE_BPS),) \
		$(if $(COMMISSION),--commission-per-share $(COMMISSION),)

run-tick:
	@if [ -z "$(STRATEGY)" ] || [ -z "$(ASOF)" ]; then \
		echo "Usage: make run-tick STRATEGY=dual_momentum_weekly ASOF=2025-07-04"; \
		exit 1; \
	fi
	docker compose exec app python scripts/run_strategy_tick.py \
		--strategy $(STRATEGY) --asof $(ASOF)

scheduler-start:
	docker compose exec -d app python scripts/start_scheduler.py
	@echo "Scheduler started in background. Tail logs with: make logs"

promote:
	@if [ -z "$(STRATEGY)" ] || [ -z "$(CAPITAL)" ] || [ -z "$(BY)" ]; then \
		echo "Usage: make promote STRATEGY=dual_momentum_weekly CAPITAL=5000 BY=ops [FORCE=1]"; \
		exit 1; \
	fi
	docker compose exec app python scripts/promote_strategy.py \
		--strategy $(STRATEGY) --capital $(CAPITAL) --by $(BY) \
		$(if $(FORCE),--force,)

demote:
	@if [ -z "$(STRATEGY)" ] || [ -z "$(BY)" ] || [ -z "$(REASON)" ]; then \
		echo "Usage: make demote STRATEGY=dual_momentum_weekly BY=ops REASON='drift threshold breached'"; \
		exit 1; \
	fi
	docker compose exec app python scripts/demote_strategy.py \
		--strategy $(STRATEGY) --by $(BY) --reason "$(REASON)"

test:
	pytest tests/unit -v

test-int:
	pytest tests/integration -v -m integration

lint:
	ruff check src tests

typecheck:
	mypy src/tradingtool

format:
	ruff format src tests
	ruff check --fix src tests

check: lint typecheck test frontend-typecheck frontend-lint frontend-test

frontend-install:
	cd frontend && npm install

frontend-dev:
	cd frontend && npm run dev

frontend-build:
	cd frontend && npm run build

frontend-test:
	cd frontend && npm test

frontend-typecheck:
	cd frontend && npm run typecheck

frontend-lint:
	cd frontend && npm run lint
