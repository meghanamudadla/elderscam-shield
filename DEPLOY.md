# Deploying Scam Shield

The app is two pieces:

| Piece    | What it is                          | Where it runs                                |
|----------|-------------------------------------|----------------------------------------------|
| backend  | FastAPI (uvicorn) + LangGraph; optional provider integrations | any Python 3.11 host / container |
| frontend | static React build (Vite `dist/`)   | any static host / nginx, with `/api` proxied to the backend |

There is **no database** — community reports live in backend memory (lost on
restart; see "Before production" below).

## Prerequisites

1. Put the project in a Git repo and push it to GitHub (all three options below
   consume the repo):
   ```bash
   cd scam-shield
   git init && git add . && git commit -m "Scam Shield"
   gh repo create scam-shield --private --source . --push   # or push manually
   ```
2. Provider keys are optional. Without them the app uses offline analysis
   rules; configure only the integrations you want to enable.

---

## Option A — Docker (any VPS / your own server)

Everything is already prepared (`backend/Dockerfile`, `frontend/Dockerfile`,
`frontend/nginx.conf`, `docker-compose.yml`). nginx serves the built SPA and
proxies `/api/*` to the backend container. The backend runs as a non-root user
with a health check, and nginx adds security headers.

```bash
cd scam-shield
# Optionally create an untracked .env beside docker-compose.yml with provider keys.
docker compose up -d --build
```

Open `http://YOUR_SERVER:8080`. Docker Compose defaults `APP_ENV` to
`production` (interactive API docs disabled) and passes the optional provider
keys, model overrides, CORS origins, and feature switches to the backend.
Logs: `docker compose logs -f`. Updates: `git pull && docker compose up -d --build`.

> The tesseract.js OCR worker downloads its language data (~10–20 MB) from a
> CDN on first use in the browser — no server-side setup needed.

## Option B — Free cloud tiers (backend + frontend separately)

### 1. Backend → Render (or Railway / Fly.io)

1. [render.com](https://render.com) → **New → Web Service** → connect the GitHub repo.
2. Settings:
   - **Root directory**: `backend`
   - **Build command**: `python -m pip install -r requirements.lock`
   - **Start command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Environment variables** (set in the Render dashboard → Environment tab):
     - `APP_ENV=production`
     - `GROQ_API_KEY` (optional; [Groq](https://console.groq.com)) — enables AI verdicts; unset uses offline rules.
     - `GEMINI_API_KEY` (optional; [Google AI Studio](https://aistudio.google.com/app/apikey)) — enables Gemini vision and translation.
     - `OCRSPACE_API_KEY` (optional) — enables OCR.space extraction fallback.
     - `TAVILY_API_KEY` (optional) — enables phone-number web verification.
     - `CORS_ORIGINS` — set the exact frontend origin(s) if the frontend calls this backend cross-origin.
3. Deploy → note your URL, e.g. `https://scam-shield.onrender.com`.
   Verify: open `https://scam-shield.onrender.com/health` → `{"status":"ok"}`.

> Render free instances spin down after inactivity, so the first request can
> take 50 seconds or more. Screenshot vision extraction now falls back to
> on-device OCR after 12 seconds, but message analysis can still experience a
> cold start. Use an always-on instance for consistently low latency.

### 2a. Frontend → Netlify (same-origin `/api`, no extra config)

1. Netlify → **Add new site → Import from Git** → repo, root `frontend`.
2. Build command `npm run build`, publish dir `dist` — both are already set in
   `frontend/netlify.toml`.
3. Open `frontend/netlify.toml` and replace `YOUR-BACKEND-URL.example.com` with
   your Render URL, commit, redeploy. Netlify proxies `/api/*` to it, so no CORS
   or build-time env is needed.

### 2b. Frontend → Vercel (build-time env instead of a proxy)

1. [vercel.com](https://vercel.com) → **Import project** → repo, framework **Vite**,
   root `frontend` (build `npm run build`, output `dist`).
2. Add an environment variable **at build time**: `VITE_API_BASE` =
   `https://scam-shield.onrender.com` (the frontend prepends this to all API
   calls). On the backend, set `CORS_ORIGINS` to the exact Vercel site origin
   (for example, `https://your-site.vercel.app`); wildcard origins are rejected.
3. Deploy. Redeploy after changing the URL.

---

## Environment variables

| Where | Variable | Required | Effect |
|-------|----------|----------|--------|
| Backend | `GROQ_API_KEY` | no | Enables Groq AI analysis; unset uses offline rules. |
| Backend | `GEMINI_API_KEY` | no | Enables Gemini screenshot extraction and translation. |
| Backend | `OCRSPACE_API_KEY` | no | Enables OCR.space screenshot extraction. |
| Backend | `TAVILY_API_KEY` | no | Enables phone-number web checks. |
| Backend | `GROQ_MODEL` | no | Defaults to `openai/gpt-oss-120b`. |
| Backend | `GEMINI_VISION_MODEL`, `GEMINI_TRANSLATION_MODEL` | no | Both default to `gemini-3.8-flash`. |
| Backend | `ENABLE_WEB_VERIFY`, `ENABLE_VISION`, `ENABLE_OCRSPACE`, `ENABLE_TTS` | no | Each defaults to `true`; set an individual flag to `false` to disable that service. |
| Backend | `CORS_ORIGINS` | no | Comma-separated explicit origin allowlist; wildcard is rejected. |
| Backend | `APP_ENV` | no | Set to `production` to disable `/docs` and `/redoc`. |
| Frontend build (Vercel) | `VITE_API_BASE` | no | Backend URL; unset uses same-origin `/api`. |
| Docker Compose `.env` | Provider keys and feature flags above | no | Compose passes configured values to the backend; all provider keys may be left unset. |

## Before production (important)

- **Reports are in-memory** — up to 5,000 redacted reports are retained and
  lost on restart. The summary endpoint counts only the last seven days.
- **CORS** uses explicit origins, with local development origins as the
  default. Set `CORS_ORIGINS` to your deployed frontend origins when exposing
  the API cross-origin.
- **Rate limiting** applies to `/analyze`, `/speak`,
  `/extract-message-from-image`, and `/reports`. Review the limits and trust
  proxy configuration (the server-observed client IP) for your hosting
  platform before public launch.
- **Privacy**: reports redact digit runs, phone numbers, emails, and URLs.
  Raw analyzed messages are not stored in reports or written to server logs.
- **TLS**: put the Docker setup behind Caddy/nginx with HTTPS (Certbot or
  Caddy's automatic HTTPS).