# Data Lens (Universal Edition)

> **"Your Data. Your Questions. Intelligent Insights."**  
> Domain-agnostic AI-powered Business Intelligence, Statistical Forecasting & Data Analytics Platform.

## Architecture Overview

Data Lens separates deterministic computation (**Python + DuckDB + Pandas + Statsmodels + Scikit-learn**) from natural-language planning and narration (**Google Gemini API or Built-in Rule Engine**). The LLM never computes numbers and never emits executable Python.

```mermaid
flowchart LR
  User["Browser UI (Next.js App Router)"] -->|"/api/v1 rewrite proxy (httpOnly Cookie)"| API["FastAPI Backend"]
  API -->|"Validate Cookie + CORS + Rate Limit"| Ingest["Universal Ingestion & Normalizer"]
  Ingest -->|"Immutable Raw + Ephemeral Parquet"| Storage["Per-Session Temp Storage"]
  API -->|"SQLite Metadata Only"| MetaDB["SQLite (Sessions & Settings)"]
  API -->|"Parameterized Queries"| Duck["DuckDB Engine (KPIs, Joins, Explorer, Pareto)"]
  API -->|"Schema Whitelist + sqlglot AST Guard"| Assist["Ask Data Lens (Gemini / Built-in Mode)"]
  Assist --> Duck
  API -->|"Chronological Holdout + Zero-Leakage ML"| ML["Statsmodels / Scikit-learn Studio"]
  API -->|"ReportLab + OWASP CSV Guard"| Export["Executive PDF & Safe CSV"]
```

### Privacy & Security Model
- **Unguessable Session Isolation**: Each session gets an `httpOnly; SameSite=Lax` cookie (`datalens_session_token`, automatically `Secure` in production) matched against `sessionId`, verified on every request.
- **Ephemeral Parquet Storage**: Uploaded files are normalized into temporary per-session Parquet files (`SESSION_STORAGE_DIR`), never committed to the repo, and wiped automatically upon session deletion/expiry unless saved.
- **SQL & Export Guards**: Assistant queries execute strictly as a single read-only `SELECT` over `active_table` verified by `sqlglot` against whitelisted column names. All CSV exports pass through an OWASP formula-injection guard (`sanitize_csv_cell`).
- **Backend-Only AI Keys**: `GEMINI_API_KEY` stays strictly in backend `.env`; without a key, Data Lens runs smoothly in **Built-in mode**.

---

## Local Setup (`C:\dev\datalens`)

> [!NOTE]
> **Node.js LTS Fallback Note**: Verified locally with Node `v26.9.0`. If you encounter native addon or tooling issues on a newer Node release, switch to **Node 20 LTS** or **Node 22 LTS** (`nvm use 22`).

### 1. Environment Variables
Copy `.env.example` to `.env` in `C:\dev\datalens` (set `GEMINI_API_KEY` and `GEMINI_MODEL` optionally).

### 2. Backend (`C:\dev\datalens\backend`)
```powershell
cd C:\dev\datalens\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
ruff check app tests scripts
mypy app
pytest -vv -o addopts=""
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend (`C:\dev\datalens\frontend`)
```powershell
cd C:\dev\datalens\frontend
npm install
npm run typecheck
npm run lint
npm run build
npm run dev
```
Open `http://localhost:3000`.

### 4. End-to-End Playwright Suite & Stress Fixture Generator
```powershell
cd C:\dev\datalens
node frontend/scripts/run-e2e.mjs

# Optional: generate non-committed 220-col & 1M-row stress fixtures in data/generated/
cd C:\dev\datalens\backend
.\.venv\Scripts\python.exe scripts\generate_test_fixtures.py
```

---

## Docker & Cloud Deployment
- **Docker Compose (Local Production Simulation)**:
  ```powershell
  cd C:\dev\datalens
  docker compose up --build
  ```
- **Backend (`render.yaml` / `backend/Dockerfile`)**: Deploy FastAPI on Render with `APP_ENV=production`, `COOKIE_SECURE=true`, generated `SESSION_SECRET`, and explicit `CORS_ORIGINS`.
- **Frontend (`frontend/vercel.json` / `frontend/Dockerfile`)**: Deploy Next.js on Vercel with `BACKEND_INTERNAL_URL` pointing to your Render backend URL so `/api/v1/:path*` stays same-origin.

---

## Completed Build Phases (1–10)
- **Phase 1**: Project architecture, FastAPI health & `httpOnly` session API, landing page, responsive app shell, command palette (`Ctrl+K`).
- **Phase 2**: Universal ingestion (`CSV`, `TSV`, `TXT`, `XLSX/XLS/XLSM` multi-sheet, `JSON`, `Parquet`, `ZIP`), magic-byte/zip-slip/ZIP-limit guards, locale decimals, Excel serial dates, `0–1` percentages.
- **Phase 3a & 3b**: 3-layer Type → Role → Domain inference, exact weighted Data Quality Score (`0.35*C + 0.25*U + 0.25*V + 0.15*K`), capability matrix, cleaning + snapshot undo, exact DuckDB candidate-key detection (`1:1`, `1:N`, `N:M`) & pre-aggregated joins with measure audit.
- **Phase 4a & 4b**: DuckDB overview KPIs using dataset column labels and max date, global filters, `"How this was calculated"` popovers, Data Explorer grid, pivot builder, custom charts, Pearson correlations, PNG & sanitized CSV exports.
- **Phase 5**: Period-over-period comparisons (`pct_change=None` on zero baselines), Pareto 80/20 concentration, associative driver breakdown (`associated with`), role-gated Smart Insights.
- **Phase 6**: Ask Data Lens (`Built-in mode` & `Gemini AI mode`), schema-generated prompts, follow-up context, `sqlglot` AST single-`SELECT` guard, SQL & QueryPlan audit drawer.
- **Phase 7**: Time-series forecasting tournament (Naive, Moving Average, Linear Trend, Holt-Winters ETS, ARIMA) with chronological rolling-origin validation, zero train/test leakage, `safe_mape`, confidence bands, plus Entity Cohorts, dataset-max-date RFM, silhouette-selected K-Means + 2D PCA, and leakage-guarded supervised baseline.
- **Phase 8**: ReportLab multi-section executive PDF export, formula-safe CSV export, mobile responsive navigation.
- **Phase 9**: Built-in Demo Presets (Olist 3-table, Superstore, HR) clearly labeled `"Demo data"`, 8-fixture robustness matrix (up to 1,000,000 rows & 220 columns), security/privacy audit.
- **Phase 10**: Dockerfiles, `docker-compose.yml`, `render.yaml`, `vercel.json`, documentation & portfolio demo guide.

---

## Live 5-Minute Demo Script (Portfolio Walkthrough)
1. **Universal Upload & Quality (`/app/upload` → `/app/explorer`)**: Load the **HR Workforce** or messy CSV first to show Data Lens inferring HR domain with zero retail assumptions, weighted Data Quality Score breakdown, and reversible Cleaning Undo.
2. **Multi-Table Integrity (`/app/relationships`)**: Load the **Olist E-Commerce** multi-table demo (`orders`, `order_items`, `customers`), show exact DuckDB `1:N` detection on `order_id`, and demonstrate how pre-aggregating `order_items` prevents measure inflation (`SUM(price)` conserved).
3. **Adaptive BI & Smart Insights (`/app/analytics`)**: Switch datasets and show KPI labels, max-date anchoring (`Latest in dataset`), global filters, Pareto 80/20, and `"How this was calculated"` transparency.
4. **Ask Data Lens (`/app/assistant`)**: Run a suggested prompt and a follow-up (`"what about by ..."`), expanding the `sqlglot`-validated SQL & `QueryPlan` drawer.
5. **Forecasting, ML & PDF Report (`/app/forecasting`, `/app/entities`, `/app/reports`)**: Show rolling-origin champion selection with `"Estimates, not guarantees"`, K-Means PCA clusters, and download a multi-section ReportLab PDF.

## B.Tech Data Science Interview Talking Points
- **Why DuckDB + Parquet instead of running everything in Pandas?** DuckDB executes columnar aggregations and multi-table exact key checks over 1M-row Parquet files in sub-second memory footprint with SQL transparency.
- **How do you guarantee the AI Assistant never hallucinates metrics?** The LLM only outputs a Pydantic-validated `QueryPlan` over whitelisted column names; `sqlglot` verifies single-`SELECT` read-only AST semantics, DuckDB computes the numbers, and the narrator only verbalizes returned rows.
- **How do you prevent data leakage in forecasting and ML?** Time-series models evaluate via chronological rolling-origin folds (`train[:split_idx]`) where future observations never touch scalers or trend fits; supervised ML enforces `train_test_split` before imputation/encoding inside `sklearn.pipeline.Pipeline` and warns on ID/high-cardinality columns.
- **How do you avoid 1:N join fan-out errors?** Before joining tables, exact DuckDB `COUNT(*)` vs `COUNT(DISTINCT key)` checks detect `1:N` cardinality and pre-aggregate child numeric measures to the parent grain, auditing `sum_before == sum_after`.
