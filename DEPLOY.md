# Deploying Data Lens to a Public URL (Render + Vercel Free Tier)

This guide walks you step by step through publishing **Data Lens** using **GitHub** + **Render (FastAPI backend)** + **Vercel (Next.js frontend)** so the browser communicates with **one public domain** via Next.js `/api` rewrites.

---

## Architecture in Production
- Browser requests go to `https://<your-vercel-app>.vercel.app/api/v1/...`.
- Next.js rewrites `/api/:path*` to `BACKEND_URL` (`https://<your-render-service>.onrender.com/api/:path*`).
- Because everything stays same-origin from the browser's perspective, the `httpOnly; SameSite=Lax; Secure=true` session cookie works cleanly across desktop and mobile browsers without exposing backend API keys.

---

## Step 1: Push Your Repository to GitHub
1. Create a new empty repository on GitHub (e.g., `datalens`) **without** a README or `.gitignore`.
2. In PowerShell inside `C:\dev\datalens`, add your GitHub remote and push the clean initial commit:
   ```powershell
   cd C:\dev\datalens
   git branch -M main
   git remote add origin https://github.com/<YOUR_GITHUB_USERNAME>/datalens.git
   git push -u origin main
   ```

---

## Step 2: Deploy the Backend on Render (Free Tier, Python 3.11)
1. Sign in to [Render](https://dashboard.render.com/) with your GitHub account.
2. Click **New +** -> **Blueprint** (or **Web Service** if configuring manually).
3. Connect your `datalens` GitHub repository. Render automatically detects [`render.yaml`](render.yaml):
   - **Root Directory**: `backend`
   - **Runtime**: `Python` (`PYTHON_VERSION=3.11.9`)
   - **Build Command**: `pip install --upgrade pip && pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/api/v1/health`
   - **Instance Type**: `Free`
4. Fill in the prompt-required environment variables (`sync: false`):
   - `SESSION_SECRET`: paste a random 64-char hex string (generate locally with `python -c "import secrets; print(secrets.token_hex(32))"`).
   - `CORS_ORIGINS`: temporarily enter `http://localhost:3000` (we will update this with your real Vercel URL right after Step 3).
   - `GEMINI_API_KEY`: paste your Google Gemini API key, **or leave blank** to run in **Built-in mode**.
5. Confirm all remaining env vars from `render.yaml` are set (`APP_ENV=production`, `COOKIE_SECURE=true`, `SESSION_STORAGE_DIR=/tmp/datalens_sessions`, `METADATA_DB_PATH=/tmp/datalens_meta.db`, `MAX_UPLOAD_MB=25`, `MAX_SESSION_MB=100`).
6. Click **Apply** / **Deploy** and wait 2–4 minutes until status turns **Live**.
7. Copy your public Render backend URL from the top of the Render dashboard (e.g. `https://datalens-backend.onrender.com`) and open `https://<your-render-url>/api/v1/health` to confirm `"status": "ok"`.

---

## Step 3: Deploy the Frontend on Vercel (Free Tier)
1. Sign in to [Vercel](https://vercel.com/) with GitHub and click **Add New...** -> **Project**.
2. Import your `datalens` GitHub repository.
3. Under **Configure Project**:
   - **Framework Preset**: `Next.js`
   - **Root Directory**: click **Edit** and select **`frontend`**
4. Expand **Environment Variables** and add:
   - **Name**: `BACKEND_URL`
   - **Value**: `https://<your-render-url>.onrender.com` *(no trailing slash)*
   - *(Do NOT set `NEXT_PUBLIC_API_URL`; leave it unset so requests use `/api/v1/...` through the Next.js rewrite proxy.)*
5. Click **Deploy** and wait 1–2 minutes until Vercel finishes building.
6. Copy your final public Vercel URL (e.g. `https://datalens-xyz.vercel.app`).

---

## Step 4: Connect Vercel URL Back to Render CORS
1. Go back to your Render dashboard -> **datalens-backend** -> **Environment**.
2. Edit `CORS_ORIGINS` to include your exact Vercel domain (comma-separated if using custom domain too, **never `*`**):
   ```text
   https://datalens-xyz.vercel.app
   ```
3. Save changes (Render restarts automatically in ~20 seconds).

---

## Step 5: Post-Deploy Smoke-Test Checklist
Once both Render and Vercel show **Live / Ready**, open `https://<your-vercel-url>` from your laptop or phone and test:
1. **Open Public URL & Session Check**: Click **Open Workspace** (`/app/upload`). Wait up to ~45s if Render is waking up from sleep, then confirm the top bar shows `Built-in Mode` (or `AI Mode`) and `Session <id>`.
2. **Load a Demo Dataset**: Click **Load Demo Dataset** on **Retail Superstore** or **Olist E-Commerce** -> confirm tables load with the **Demo data** badge.
3. **Upload a CSV**: Drag and drop or browse a local CSV (under 25 MB), click **Inspect & Validate** -> **Process & Load Data**, then open **Data Explorer** & **Analytics** to verify KPIs and charts populate.
4. **Ask the Assistant**: Open **AI Assistant**, click a suggested question (or type `"What is the total ..."`), verify the table/chart renders and **How this was calculated** expands cleanly.
5. **Download PDF Report**: Open **Reports**, click **Download Executive PDF Report**, and verify a valid `.pdf` downloads and opens on your device.

---

## Known Free-Tier Limits
- **Render Cold Starts / Idle Sleep**: Free Render web services spin down after **15 minutes of inactivity**. The first request after sleeping takes **30–60 seconds** while Uvicorn boots.
- **Ephemeral Data & Sessions**: Render's free tier has no persistent disk across restarts/redeploys; `/tmp/datalens_sessions` (uploaded Parquet files) and `/tmp/datalens_meta.db` reset whenever the instance sleeps or redeploys.
- **Memory & File Size Caps**: Render free tier provides **512 MB RAM**. `MAX_UPLOAD_MB` is set to **25 MB** (`MAX_SESSION_MB=100`) to keep DuckDB/Pandas operations safely within memory limits.
