# Card: FX Rate Ingest

**Pillar:** Registry (`clients/fx/`) + Brain (`services/fx_service.py`, `services/scheduler/jobs/fx_ingest.py`)
**Status:** Implemented in Plan 16
**Spec:** Section 13 (Scheduler & Job Catalog — fx_ingest), Section 16 (Frontend — Markets FX column)

## 1. Purpose

Populate `fx_rates_daily` so the dashboard, strategies registry, and Markets page can normalize per-strategy currencies into `REPORTING_CURRENCY` (default `EUR`). Source: Frankfurter API (free, no key, ECB reference rates). The conversion helper is graceful: when a rate is missing, the original amount passes through with `ok=False` so the UI can warn instead of guessing.

## 2. Surface

| Layer | What |
|---|---|
| Client | `FrankfurterClient` — async httpx wrapper over `/latest` + `/{date}` |
| Service | `ingest_fx_rates(base, quotes, asof?)` — pull + UPSERT; `get_fx_rate` (latest ≤ asof, with inverse-pair fallback); `convert_to` |
| Job | `fx_ingest_job` (cron 17:00 UTC daily) discovers distinct market currencies and ingests against `REPORTING_CURRENCY` |
| CLI | `scripts/ingest_fx_rates.py` + `make ingest-fx` |
| API | `GET /markets` surfaces `fx_rate_to_reporting` per market row |

## 3. Why Frankfurter

- Public domain, no auth
- Daily ECB reference rates from 1999-01-04
- Sufficient for v1 portfolio rollups; production / many-strategy use should pin a paid provider with SLAs

## 4. Test coverage

- `tests/integration/test_fx_service.py` — `get_fx_rate` (latest ≤ asof + inverse-pair fallback + missing) + `convert_to` (passthrough on same-ccy + fallback on missing rate)

## 5. Future

- Multi-source priority (e.g., Bloomberg / OANDA) with provider fallback
- Intraday FX (when v2 adds intraday strategies)
- Historical backfill CLI flag for arbitrary date ranges
