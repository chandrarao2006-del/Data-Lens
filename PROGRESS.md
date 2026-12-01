# Data Lens — Progress Log

## Phases 1–4b (Baseline Complete)
- **What works**:
  - Phase 1: Project scaffold in `C:\dev\datalens`, FastAPI backend + Next.js App Router frontend with `/api/v1` proxy, SQLite metadata store, `httpOnly; SameSite=Lax` session cookie isolation (`Secure` in production), explicit CORS origins with credentials.
  - Phase 2: Universal file ingestion (`CSV`, `TSV`, `TXT`, `XLSX`, `XLS`, `XLSM`, `JSON`, `Parquet`, `ZIP`) with magic-byte validation, zip-slip protection, `MAX_ZIP_FILES=50`, encoding/delimiter detection, European decimals, Excel serial dates, chunked Parquet storage, and `0–1` percentage storage.
  - Phase 3a & 3b: 3-layer Type → Role → Domain semantic engine, weighted Data Quality Score (`0.35*Completeness + 0.25*Uniqueness + 0.25*Validity + 0.15*Consistency`), capability matrix, interactive schema mapping override, cleaning preview/apply/snapshot-undo, exact DuckDB multi-table candidate key detection, pre-aggregated 1:N joins with measure conservation audit.
  - Phase 4a & 4b: DuckDB query engine, domain-adaptive KPI cards using dataset column labels and max date, global filters, Data Explorer (grid, pivot, custom chart builder, PNG & OWASP formula-safe CSV export), and `How this was calculated` audit popovers.

## Phase 5: Period Comparisons, Pareto 80/20, Driver Associations & Smart Insights
- **What works**:
  - Backend: `POST /api/v1/sessions/{session_id}/tables/{table_id}/compare` and `/insights` (`app/models/insights.py`, `app/services/analytics/comparisons.py`, `app/services/insights/engine.py`, `app/api/v1/insights.py`).
  - Period-over-period comparisons using dataset's own max date (`pct_change=None` with explicit note on zero baselines), Pareto 80/20 concentration, associative driver breakdown (`associated with`, never causal claims), and role-gated Smart Insights with explicit `SkippedInsightRule` (`Requires: <roles>`).
  - Frontend: `ComparisonsTab.tsx` & `InsightsTab.tsx` inside `/app/analytics` plus `e2e/phase5.spec.ts` (screenshots reviewed).
- **Incomplete**: None.
- **Test counts**: Backend `pytest` `33 passed, 1 skipped` (`test_optional_real_superstore_total_sales` skipped when `Sample - Superstore.csv` is absent); `ruff` & `mypy` clean; Frontend `typecheck`, `lint`, and Playwright E2E `10 passed` (`0` console errors).
- **Commands**:
  - Backend: `cd C:\dev\datalens\backend; .\.venv\Scripts\python.exe -m pytest -vv -o addopts=""`
  - Frontend: `cd C:\dev\datalens\frontend; npm run typecheck; npm run lint`
  - E2E: `cd C:\dev\datalens; node frontend/scripts/run-e2e.mjs`
- **Manual test checklist**: Upload any dataset with date + measure + dimension, open `/app/analytics`, switch to `Period Comparisons & Pareto` and `Smart Insights`, verify `How this was calculated` popovers, and upload an HR/no-date file to confirm time-series insights appear under skipped rules with `Requires: date`.

## Phase 6: Ask Data Lens (Built-in Rule Engine + Gemini QueryPlan + sqlglot Guard)
- **What works**:
  - Backend: `GET /api/v1/sessions/{session_id}/tables/{table_id}/assistant/suggestions` & `POST .../assistant/ask` (`app/models/assistant.py`, `app/services/assistant/provider.py`, `rule_fallback.py`, `planner.py`, `orchestrator.py`, `app/api/v1/assistant.py`).
  - Works completely with NO API key (`Built-in mode`), supports multi-turn follow-up context (`conversation_id`), schema-driven suggested questions, dynamic column whitelist validation, `sqlglot` AST single-`SELECT`-on-`active_table` guard, and sliding-window per-session rate limiting (`AI_RATE_LIMIT_PER_MIN`).
  - Frontend: `/app/assistant` with `"Built-in mode"` / `"AI mode"` badge, schema suggested pills, inline Recharts bar/line charts, result tables, expandable SQL & QueryPlan drawer, and `HowCalculatedPopover`.
- **Incomplete**: None.
- **Test counts**: Backend `pytest` `36 passed, 1 skipped` (`3` new Phase 6 tests covering Built-in Q&A/follow-ups, HR role gating, SQL injection / malicious QueryPlan rejection & rate limit); `ruff` & `mypy` (`46` files) clean; Frontend `typecheck`, `lint`, and Playwright E2E `11 passed` (`0` console errors).
- **Commands**: Same verification commands as Phase 5 (`test_phase6_assistant.py` & `e2e/phase6.spec.ts` added).
- **Manual test checklist**: Upload any dataset, open `/app/assistant`, verify `"Built-in mode"` badge, click a suggested question, inspect `"How this was calculated (SQL & QueryPlan)"`, and ask a follow-up like `"what about by <dimension>"`.

## Phase 7: Time-Series Forecasting, Entity Intelligence & ML Studio
- **What works**:
  - Backend: `POST /api/v1/sessions/{session_id}/tables/{table_id}/forecast`, `/entities/overview`, `/ml/cluster`, `/ml/supervised` (`app/models/forecasting.py`, `app/models/entity.py`, `app/services/forecasting/forecaster.py`, `app/services/entity/rfm_cohort.py`, `app/services/entity/ml_studio.py`, `app/api/v1/forecasting.py`, `app/api/v1/entity.py`).
  - Rolling-origin evaluation across Naive, Moving Average, Linear Trend, Holt-Winters ETS, and ARIMA with per-frequency/per-model minimum history checks, `safe_mape` handling on zero actuals, seasonal decomposition, `"Estimates, not guarantees"` disclaimer, and strict zero future leakage.
  - Entity repeat rate, monthly cohort retention matrix, dataset-max-date RFM segmentation, silhouette-selected K-Means + 2D PCA, and opt-in 80/20 leakage-guarded supervised baseline.
  - Frontend: `/app/forecasting` & `/app/entities` + `e2e/phase7.spec.ts` (all 3 screenshots reviewed).
- **Incomplete**: None.
- **Test counts**: Backend `pytest` `39 passed, 1 skipped` (`3` new Phase 7 tests proving zero train/test leakage, minimum history refusals, safe MAPE, RFM/cohorts, clustering & supervised warnings); `ruff` & `mypy` (`53` files) clean; Frontend `typecheck`, `lint`, and Playwright E2E `12 passed` (`0` console errors).
- **Commands**: Standard verification commands (`test_phase7_forecasting_entity.py` & `e2e/phase7.spec.ts` added).
- **Manual test checklist**: Upload a dataset with 12+ months, `customer_id`, and numeric measures; verify Forecasting leaderboard & confidence intervals on `/app/forecasting`, then verify Cohorts/RFM and ML Studio K-Means + PCA on `/app/entities`.

## Phase 8: ReportLab PDF & Formula-Safe CSV Exports + Responsive Polish
- **What works**:
  - Backend: `POST /api/v1/sessions/{session_id}/tables/{table_id}/reports/pdf` (multi-section ReportLab PDF: metadata/Demo flag, Data Quality table, Adaptive KPIs, Smart Insights + Actions, optional Forecast table + disclaimer, Audit Trail) and `POST .../reports/csv` (OWASP CSV formula-injection sanitized export).
  - Frontend: `/app/reports` live preview + PDF/CSV download, Recharts instant line rendering (`isAnimationActive={false}`), and responsive mobile sidebar breakpoint (`hidden md:flex` + mobile menu access).
- **Incomplete**: None.
- **Test counts**: Backend `pytest` `40 passed, 1 skipped` (`1` new Phase 8 test verifying `%PDF-` binary output & `=HYPERLINK` CSV sanitization); `ruff` & `mypy` (`55` files) clean; Frontend `typecheck`, `lint`, and Playwright E2E `13 passed` (`0` console errors, including PDF download & `390x844` mobile zero-overflow check).
- **Commands**: Standard verification commands (`test_phase8_reports.py` & `e2e/phase8.spec.ts` added).
- **Manual test checklist**: Open `/app/reports`, toggle insights/forecast checkboxes, download Executive PDF and inspect its tables/disclaimer, download CSV and open in a spreadsheet tool safely.

## Phase 9: 8-Fixture Robustness Matrix, Demo Presets & Security/Privacy Audit
- **What works**:
  - Backend: `GET /api/v1/presets` & `POST /api/v1/sessions/{session_id}/presets/{preset_id}` (`olist_ecommerce`, `superstore_retail`, `hr_workforce`, using `data/raw/` when present or clearly labeled `Synthetic demo data` with `is_demo_data=True`), plus `backend/scripts/generate_test_fixtures.py` for non-committed 220-col & 1M-row stress fixtures.
  - Fixed target/dimension duplicate-column guard in `app/services/insights/engine.py` caught by tiny-dataset robustness testing.
  - Frontend: Quick-Start Demo Datasets cards on `/app/upload` + `e2e/phase9.spec.ts` (desktop & mobile screenshots reviewed).
- **Incomplete**: None (`test_optional_real_superstore_total_sales` skipped only when optional local `data/raw/Sample - Superstore.csv` is not supplied).
- **Test counts**: Backend `pytest` `43 passed, 1 skipped` (3 new Phase 9 tests covering Olist 1:N `SUM(price)` conservation, 220-col + 1,000,000-row DuckDB performance, tiny no-date degradation, cross-session 401/403 isolation, CORS safety & temp Parquet cleanup); `ruff` & `mypy` (`57` files) clean; Frontend `typecheck`, `lint`, and Playwright E2E `14 passed` (`0` console errors).
- **Commands**: `cd C:\dev\datalens\backend; .\.venv\Scripts\python.exe scripts\generate_test_fixtures.py` (optional standalone stress fixture generator).
- **Manual test checklist**: Click `Load Demo Dataset` on Olist E-Commerce (`Synthetic demo data`) on `/app/upload`, navigate to `/app/relationships`, confirm `order_id` 1:N join with pre-aggregation, and verify `SUM(price)` conservation.

## Phase 10: Docker, Cloud Deployment Configs & Final Documentation
- **What works**:
  - Containerization & Deploy: `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `render.yaml`, `frontend/vercel.json`.
  - Complete `README.md` with Mermaid architecture diagram, privacy/security model, local & Docker setup commands, Phase 1–10 breakdown, 5-minute demo script, and B.Tech Data Science interview talking points.
  - Full production build (`npm run build`) verified cleanly alongside `ruff`, `mypy`, `pytest`, `typecheck`, `lint`, and Playwright E2E.
- **Incomplete**: None (`test_optional_real_superstore_total_sales` skips cleanly unless local `data/raw/Sample - Superstore.csv` is supplied; all other 43 backend tests and 14 Playwright E2E specs pass).
- **Test counts**: Backend `43 passed, 1 skipped`; Playwright E2E `14 passed` (`0` console errors); `ruff`, `mypy` (`57` files), `typecheck`, `lint`, and `npm run build` all green.
- **Commands**: `cd C:\dev\datalens; docker compose up --build` (containerized) or run backend (`uvicorn app.main:app --reload --port 8000`) and frontend (`npm run dev`).
- **Manual test checklist**: Walk through the 5-minute demo script in `README.md` across Superstore, HR Workforce, Messy CSV, and Olist Multi-Table datasets.
