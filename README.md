# Scam Shield

A bilingual (English / తెలుగు) voice-first web app that tells you whether a
suspicious message is a **scam**, **suspicious**, or **safe** — grounded in a
curated scam-pattern knowledge base, with a spoken explanation and community
reporting.

- **Backend**: FastAPI + LangGraph pipeline (retrieve → reason → format),
  TF-IDF retrieval over a knowledge base of Indian scam patterns, optional
  Groq LLM verdicts (`openai/gpt-oss-120b` by default), offline rules when no
  provider key is set.
- **Frontend**: React + Vite single page ("Lantern in the Dusk" design),
  large touch targets for elderly users, voice input (Web Speech API) and
  spoken output (speechSynthesis), community report feed.

## Run both together

Two terminals. Python 3.11+ and Node 22+ required.

**Terminal 1 — backend** (http://127.0.0.1:8000):

```bash
cd backend
python -m pip install -r requirements.lock
copy .env.example .env        # macOS/Linux: cp .env.example .env
uvicorn app.main:app --reload
```

**Terminal 2 — frontend** (http://localhost:5173):

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The Vite dev server proxies `/api/*` to the
backend automatically — no extra config.

> **Provider keys are optional.** Without `GROQ_API_KEY`, analysis uses the
> offline rules. `GEMINI_API_KEY`, `OCRSPACE_API_KEY`, and `TAVILY_API_KEY`
> enable optional translation/image extraction, OCR, and phone-number web
> verification. Groq defaults to `openai/gpt-oss-120b`; Gemini vision and
> translation default to `gemini-3.8-flash`. See `backend/.env.example` for
> model overrides and feature switches.

## Privacy

The app shows a bilingual privacy notice on first use. It explains which
configured services may process submitted messages, screenshots, phone numbers,
and spoken explanations, and what is saved in community reports. The notice can
be dismissed once per browser. Set `ENABLE_WEB_VERIFY`, `ENABLE_VISION`,
`ENABLE_OCRSPACE`, or `ENABLE_TTS` to `false` in the backend environment to
disable those features; see `backend/.env.example`. Raw message text is not
written to server logs or stored in community reports.

## What's real vs. placeholder

| Piece                    | Now                                                         | Production target                |
|--------------------------|-------------------------------------------------------------|----------------------------------|
| Retrieval                | TF-IDF + cosine similarity over ~13 in-code patterns        | Vector DB + embeddings           |
| Verdicts                 | Groq LLM (if key set) / deterministic mock reasoner offline | LLM + human-in-the-loop review   |
| Community reports        | In-memory list (lost on restart)                            | PostgreSQL + spam/rate limiting  |
| CORS                     | Explicit origins from `CORS_ORIGINS` (no wildcard default)  | Configure the deployed frontend origin |

## Layout

```
backend/    FastAPI app (app/main.py), pipeline (app/langgraph_pipeline.py),
            KB (app/knowledge_base.py), retriever, LLM wrapper, tests
frontend/   React + Vite app (src/App.jsx)
```

See `backend/README.md` for endpoints, env vars, and test commands.

## API at a glance

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Health check |
| `POST` | `/analyze` | Analyze `{ "message": "...", "language": "en" or "te" }`; returns verdict, confidence, reasoning, red flags, advice, matched patterns, and `source` (`ai` or `offline_rules`). |
| `POST` | `/speak` | Convert `{ "message": "...", "language": "en" or "te" }` to MP3; browser speech is the frontend fallback. |
| `POST` | `/extract-message-from-image` | Extract `{ "text": "..." }` from an image upload (8 MB maximum); client-side OCR is the final fallback. |
| `POST` | `/reports` | Submit a redacted snippet, verdict, and optional known pattern category (or `other`). |
| `GET` | `/reports`, `/reports/summary` | Read recent community reports and the last-seven-days category summary. |