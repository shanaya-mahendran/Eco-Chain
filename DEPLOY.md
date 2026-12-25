# EcoChain Lanka — Deployment Guide (Supabase + Render + Single Vercel Project)

This guide deploys the entire EcoChain stack using:
- **Supabase** → PostgreSQL + PostGIS database
- **Render** → FastAPI backend (`ecochain-api`) + optional background worker (`ecochain-worker`)
- **Vercel (1 project)** → All 4 frontends served from one domain:
  - `/` → Landing site (`apps/landing`)
  - `/household/` → Household PWA (`apps/household`)
  - `/collector/` → Collector PWA (`apps/collector`)
  - `/portal/` → Staff / Yard / Partner / Brand / Council / Admin Portal (`apps/portal`)

---

## Step 1: Push the Repository to GitHub

The repository currently has no git commits yet. Commit and push it to GitHub first (`.env` and `dist/` are already in `.gitignore`):

```powershell
git status
git add .
git commit -m "Initial EcoChain commit with unified Vercel build and Render config"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

Double-check that `.env` does **not** appear in `git status`.

---

## Step 2: Set Up the Database on Supabase

1. Go to [supabase.com](https://supabase.com) and create a project (Free tier works for demos/pilots).
2. Enable the required extensions in **Database → Extensions**:
   - `postgis`
   - `btree_gist`
3. Open **Connect → Session pooler** (port **`5432`**, IPv4) and copy the connection string.
   - **Important:** Do **not** use Transaction mode (port `6543`). SQLAlchemy + transaction-local RLS `set_config` requires Session mode on port `5432`.
   - Format for admin/migrations:
     ```
     postgresql+psycopg://postgres.<PROJECT_REF>:<DB_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require
     ```
4. Apply the 3 SQL migrations **in order** (once):
   - Option A — using `psql`:
     ```powershell
     $ADMIN = "postgresql://postgres.<PROJECT_REF>:<DB_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require"
     psql "$ADMIN" -v ON_ERROR_STOP=1 -f db/migrations/0001_schema.sql
     psql "$ADMIN" -v ON_ERROR_STOP=1 -f db/migrations/0002_constraints.sql
     psql "$ADMIN" -v ON_ERROR_STOP=1 -v api_password="<STRONG_ECO_API_PASSWORD>" -f db/migrations/0003_rls.sql
     ```
   - Option B — Supabase **SQL Editor**: run `0001_schema.sql`, then `0002_constraints.sql`, then edit line 12 of `0003_rls.sql` to replace `:'api_password'` with your chosen password string in single quotes before running it.
5. Build the **API database URL** (restricted `eco_api` role — this is what Render uses):
   ```
   postgresql+psycopg://eco_api.<PROJECT_REF>:<STRONG_ECO_API_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require
   ```
6. Keep Supabase's public Data API unused/disabled for these tables; FastAPI stays the only writer.

---

## Step 3: Generate Production Keys

Run this locally to generate an EC P-256 signing key for pickup QR codes:

```powershell
cd services/api
uv run python ../../scripts/gen_keys.py
```

Copy the single-line `QR_PRIVATE_KEY` value (with `\n` escapes) for Render.

Also generate two long random strings (e.g. 32+ characters) for:
- `JWT_SECRET`
- `REPORT_HASH_SECRET` *(important: set this manually — [config.py](services/api/app/config.py) currently checks `JWT_SECRET` twice instead of guarding `REPORT_HASH_SECRET` in prod)*

---

## Step 4: Deploy Backend (`ecochain-api`) on Render

You can either use the included **`render.yaml`** Blueprint (**New → Blueprint**) or create the Web Service manually (**New → Web Service**):

### Manual Web Service Settings
- **Repository:** Your GitHub repo
- **Runtime:** `Docker`
- **Root Directory:** *(leave blank / repo root)*
- **Dockerfile Path:** `services/api/Dockerfile`
- **Docker Build Context Directory:** `services/api`
- **Instance Type:** `Free` (sleeps after inactivity; fine for demos) or `Starter` (always-on)
- **Health Check Path:** `/api/v1/health`

### Environment Variables on `ecochain-api`
| Key | Value |
| --- | --- |
| `APP_ENV` | `prod` *(must be `prod`, not `production`)* |
| `DATABASE_URL` | `postgresql+psycopg://eco_api.<PROJECT_REF>:<STRONG_ECO_API_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require` |
| `JWT_SECRET` | `<long random string>` |
| `JWT_TTL_MINUTES` | `60` |
| `QR_PRIVATE_KEY` | `<single-line PEM with \n escapes>` |
| `REPORT_HASH_SECRET` | `<long random string>` |
| `CORS_ORIGINS` | `https://<your-vercel-app>.vercel.app` *(update once Vercel gives you the URL)* |
| `SEED_DEMO` | `true` for demo data, `false` for production |
| `DEMO_PASSWORD` | `<strong password>` *(if `SEED_DEMO=true`)* |

After deploy finishes, copy your Render URL:
```
https://ecochain-api.onrender.com
```
Verify it in your browser: `https://ecochain-api.onrender.com/api/v1/health` should return `{"status":"ok",...}`.

### Optional: Background Worker (`ecochain-worker`)
For automatic offer timeouts, voucher expiry, and settlements:
- **New → Background Worker** (requires Render Starter/paid plan)
- **Runtime:** `Docker`
- **Dockerfile Path:** `services/worker/Dockerfile`
- **Docker Build Context Directory:** `.` (repo root)
- Same `APP_ENV`, `DATABASE_URL`, `JWT_SECRET`, `QR_PRIVATE_KEY`, `REPORT_HASH_SECRET` env vars, plus `WORKER_INTERVAL_SECONDS=15`.

---

## Step 5: Deploy ALL 4 Frontends in ONE Project on Vercel

This repo already includes **`vercel.json`** and **`scripts/build-vercel.mjs`**, which build all 4 Next.js static exports into a single `dist/` folder with subpath `basePath` routing and scoped PWA service workers.

1. Go to [vercel.com](https://vercel.com) → **Add New → Project** → import your GitHub repo.
2. Confirm the build settings (auto-detected from `vercel.json`):
   - **Framework Preset:** `Other`
   - **Root Directory:** `.` (repo root)
   - **Install Command:** `npm install`
   - **Build Command:** `npm run build:vercel`
   - **Output Directory:** `dist`
3. Add **Environment Variables** in Vercel:
   | Key | Value |
   | --- | --- |
   | `NEXT_PUBLIC_API_URL` | `https://ecochain-api.onrender.com/api/v1` |
   | `NEXT_PUBLIC_SITE_URL` | `https://<your-vercel-app>.vercel.app` *(optional — defaults to Vercel's production URL)* |
   *(All 4 app URLs — `/household`, `/collector`, `/portal`, `/` — are automatically derived from `NEXT_PUBLIC_SITE_URL` inside `scripts/build-vercel.mjs`.)*
4. Click **Deploy**.

### Your Live URLs (All on One Domain!)
- Landing: `https://<your-vercel-app>.vercel.app/`
- Household PWA: `https://<your-vercel-app>.vercel.app/household/`
- Collector PWA: `https://<your-vercel-app>.vercel.app/collector/`
- Portal: `https://<your-vercel-app>.vercel.app/portal/`

---

## Step 6: Connect CORS & Smoke Test

1. Go back to **Render → `ecochain-api` → Environment**.
2. Set `CORS_ORIGINS` to your **exact** Vercel origin (no trailing slash):
   ```
   https://<your-vercel-app>.vercel.app
   ```
   *(If you attach a custom domain later, add it comma-separated.)*
3. Trigger a redeploy on Render if it doesn't restart automatically.
4. Test the full flow in your browser:
   - Open `/` → click **Activate your sticker** → lands on `/household/activate/`
   - Open `/collector/login/` → sign in (if `SEED_DEMO=true`, use `demo.collector1`)
   - Open `/portal/login/` → sign in (`demo.admin`)
   - On mobile, verify both `/household/` and `/collector/` register their own scoped service workers and HTTPS camera QR scanning works.

---

## Notes & Troubleshooting

- **First request after Render Free Tier sleeps:** takes ~30–60 seconds to wake up. That's normal on Render Free.
- **Env var changes on Vercel:** because all 4 apps use static export (`output: 'export'`), changing `NEXT_PUBLIC_API_URL` requires a **Redeploy** in Vercel.
- **PWA origin sharing:** hosting `/household/` and `/collector/` on one domain keeps their service workers and manifests scoped separately, though they share browser origin storage (`localStorage` / IndexedDB). Separate apps use distinct token keys (`eco.household.token`, `eco.collector.token`, `eco.portal.token`).
- **Fonts:** `scripts/build-vercel.mjs` copies `packages/ui/src/fonts` into `dist/fonts` so Sinhala, Tamil, and Latin fonts resolve cleanly for every sub-app.
- **Local builds still work unchanged:** without `NEXT_PUBLIC_BASE_PATH`, `npm run dev:household`, `npm run dev:collector`, `npm run dev:portal`, and `npm run dev:landing` still run at `/` on ports 3000–3003.
