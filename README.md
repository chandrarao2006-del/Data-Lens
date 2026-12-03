# Data Lens

**Your Data. Your Questions. Intelligent Insights.**

Data Lens is a web app that turns a business data file into a dashboard, answers questions in plain English, predicts future sales and writes a report. You do not need to know coding or data science.

**Live demo:** https://data-lens-26.vercel.app
(The free server sleeps when idle. The first load can take 30 to 60 seconds.)

<!-- Add screenshots here: landing page, analytics dashboard, assistant, forecasting -->

---

## What it does

1. **Upload** a CSV, Excel, JSON, Parquet or ZIP file.
2. **Understand** it: Data Lens finds what each column means, checks data quality, and shows what it can do with your file.
3. **Explore** charts, KPIs, filters, period comparisons and customer groups.
4. **Ask** questions like "top 5 products by profit". You get the answer, a table, a chart and how it was calculated.
5. **Predict** the next months with a confidence range.
6. **Share** an executive PDF report or a safe CSV.

It works with any table of data (sales, HR, finance, surveys). E-commerce and retail get the deepest support.

---

## Features

| Feature | Description |
|---|---|
| Smart upload | CSV, TSV, TXT, XLSX, XLS, JSON, Parquet, ZIP, multi-sheet Excel. Handles messy files: title rows, European decimals, currency symbols, percentages, mixed dates, Excel serial dates |
| Data understanding | Column types, meanings and dataset domain with confidence scores. You can correct them |
| Data quality score | Completeness, uniqueness, validity and consistency, with the formula shown |
| Cleaning with undo | Remove duplicates, fill missing values, treat outliers. Preview before apply, one click to undo |
| Safe table joins | Detects keys and relationships, pre-aggregates the "many" side, and checks totals before and after the join |
| Dashboard | KPI cards, trends, global filters, period comparisons, Pareto 80/20 |
| Smart insights | Written findings with numbers, meaning and a suggested action |
| Ask Data Lens | Plain-English questions, follow-ups, "How this was calculated" panel |
| Customer intelligence | New vs repeat, cohorts, RFM segments, K-Means groups |
| Forecasting | Naive, moving average, linear trend, Holt-Winters, ARIMA with time-ordered evaluation and confidence ranges |
| Reports | Executive PDF (ReportLab) and formula-safe CSV |
| Privacy | Per-session private cookie, temporary storage, delete-my-data button |

---

## How the AI stays honest

> **Python calculates. The AI only explains.**

- The AI turns your question into a structured query plan. It never writes code that runs.
- The plan is checked against the real columns of your file, then executed with DuckDB and Pandas.
- Only the verified result is explained back to you.
- If a column does not exist, Data Lens says so instead of guessing.
- Without a Gemini key the app falls back to a built-in rule-based assistant.
- Forecasts are labelled "Estimates, not guarantees".

---

## Tech stack

**Frontend:** Next.js, React, TypeScript, Tailwind CSS, shadcn/ui, Recharts, Framer Motion, TanStack Query, Zustand

**Backend:** Python 3.11, FastAPI, Pydantic v2, Pandas, NumPy, DuckDB, PyArrow, Scikit-learn, Statsmodels, openpyxl, chardet, sqlglot, ReportLab

**AI:** Google Gemini API (backend only), with a built-in fallback assistant

**Storage:** SQLite for settings, temporary Parquet files per session

**Quality:** pytest, ruff, mypy, ESLint, TypeScript, Playwright

**Hosting:** Vercel (frontend), Render (backend), GitHub

---

## Architecture

```
Browser (Next.js on Vercel)
   |  /api rewrite (one origin, so cookies work)
   v
FastAPI backend (Render)
   Upload -> Validate -> Parse and normalise -> Parquet
   -> Profile and quality -> Types, roles, domain -> Capabilities
   -> DuckDB analytics | Insights | Forecasting | Customers | AI assistant
   -> PDF / CSV reports
```

---

## Run it on your computer

You need Python 3.11, Node.js (22 or 24 LTS recommended) and Git.

**Backend**
```bash
cd backend
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1     Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env        # then edit the values
uvicorn app.main:app --reload --port 8000
```

**Frontend**
```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000.

**Tests**
```bash
cd backend && pytest && ruff check app tests && mypy app
cd frontend && npm run typecheck && npm run lint && npm run build
```

---

## Environment variables

Copy `.env.example` to `.env`. Never commit `.env`.

| Variable | Purpose |
|---|---|
| `SESSION_SECRET` | Long random string used to sign session tokens |
| `CORS_ORIGINS` | Your frontend URL, with no trailing slash |
| `GEMINI_API_KEY` | Optional. Without it the built-in assistant is used |
| `GEMINI_MODEL` | Gemini model name |
| `BACKEND_URL` | Set on the frontend so `/api` is proxied to the backend |
| `MAX_UPLOAD_MB` | Maximum file size (default 25) |

---

## Deploy

- **Backend (Render):** connect the repo, use the Blueprint (`render.yaml`), set `SESSION_SECRET`, `CORS_ORIGINS` and optionally `GEMINI_API_KEY`.
- **Frontend (Vercel):** import the repo, set Root Directory to `frontend`, add `BACKEND_URL`.
- After Vercel gives you the link, set `CORS_ORIGINS` on Render to that link.

See `DEPLOY.md` for click-by-click steps.

---

## Security and privacy

- File type is checked by extension and real file contents. Empty, corrupt and password-protected files are rejected with friendly errors.
- Original uploads are never changed. Cleaning works on a copy with an undo log.
- Each user gets an unguessable, signed, httpOnly cookie. Sessions expire and files are deleted.
- No arbitrary code from the AI is executed. Only validated, read-only queries run.
- CSV exports neutralise spreadsheet formula injection.
- API keys live only on the backend.

Free-tier note: uploaded data is temporary and may disappear when the server restarts. Do not upload private or confidential data to the public demo.

---

## Test data

Use any retail file, such as Kaggle's Sample Superstore, or the Olist Brazilian E-Commerce dataset (place the CSV files in `data/raw/`). Built-in demo presets are synthetic and labelled as sample data.

---

## Limitations

- Free hosting sleeps when idle and data is temporary.
- Files are limited to 25 MB.
- Forecasts are estimates. Data with no trend gives near-flat predictions.
- Analysis is instant on uploaded files. Live database connections are not built yet.

## Roadmap

- Live database and API connectors
- User accounts and saved projects
- Paid hosting with persistent storage
- More languages

---

## License

Add your license here (for example MIT).

## Author

Built by [Your Name]. Connect with me on [LinkedIn](https://www.linkedin.com/).
