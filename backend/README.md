# Scam Shield — Backend

FastAPI backend for Scam Shield: retrieval-augmented scam verdicts, bilingual
(English/Telugu), with a LangGraph pipeline and community reports.

## Setup

```bash
cd backend
python -m pip install -r requirements.lock
copy .env.example .env      # provider keys are optional
uvicorn app.main:app --reload
```

The app runs at <http://127.0.0.1:8000>. Interactive docs are available at
<http://127.0.0.1:8000/docs> outside production (`APP_ENV=production` disables
them).

## Environment

| Variable | Required | Purpose |
|----------|----------|---------|
| `GROQ_API_KEY` | no | Enables AI verdicts and OCR text filtering. Default model: `openai/gpt-oss-120b`; without the key, analysis uses offline rules. |
| `GEMINI_API_KEY` | no | Enables Gemini screenshot extraction and may be used for Telugu translation. |
| `OCRSPACE_API_KEY` | no | Enables OCR.space screenshot extraction when configured. |
| `TAVILY_API_KEY` | no | Enables web checks for phone numbers found in messages. |
| `SMS_FRAUD_DATASET_PATH` | no | Optional local JSONL file; retrieves explicitly labeled SMS examples as weak AI context. |
| `GROQ_MODEL` | no | Groq model override; defaults to `openai/gpt-oss-120b`. |
| `GEMINI_VISION_MODEL` | no | Gemini screenshot model; defaults to `gemini-3.8-flash`. |
| `GEMINI_TRANSLATION_MODEL` | no | Gemini translation model; defaults to `gemini-3.8-flash`. |
| `ENABLE_WEB_VERIFY` | no | Defaults to `true`; set `false` to disable Tavily checks. |
| `ENABLE_VISION` | no | Defaults to `true`; set `false` to disable Gemini screenshot processing. |
| `ENABLE_OCRSPACE` | no | Defaults to `true`; set `false` to disable OCR.space processing. |
| `ENABLE_TTS` | no | Defaults to `true`; set `false` to disable gTTS. The frontend can use browser speech instead. |
| `CORS_ORIGINS` | no | Comma-separated explicit origin allowlist. Defaults to local development origins; `*` is rejected. |
| `APP_ENV` | no | Set to `production` to disable interactive API documentation. |
| `TRANSLATION_SELF_TEST` | no | Defaults to off; set to `true` to run the optional translation check at startup. |

### Privacy and data processing

The first-run notice describes third-party processing: configured Groq analysis,
translation providers for Telugu explanations, Tavily phone-number checks,
Gemini Vision/OCR.space screenshot extraction, and Google gTTS when Listen is
used. The browser may also use its configured speech service for fallback audio.
Community reports store and display a redacted excerpt from the first 200 input
characters, verdict, category, and timestamp; the original message is not
stored. Raw message text is not written to server logs.

When `SMS_FRAUD_DATASET_PATH` is configured, labeled examples are searched
locally. Only the retrieved labels, optional fraud-type tags, and similarity
scores are added to the Groq prompt; raw dataset messages and generated
completions are not sent. Review the dataset license before using it.
Dataset hints are used only on the Groq AI path; the offline rules fallback
does not use them.

## Endpoints

| Method | Path | Request / response |
|--------|------|--------------------|
| `GET` | `/health` | `{"status":"ok"}` |
| `POST` | `/analyze` | Request: `{"message":"...","language":"en"}` (`language` may be `en` or `te`; message maximum 5000 characters). Response fields: `verdict`, `confidence`, `reasoning`, `red_flags`, `advice`, `matched_patterns`, and `source` (`ai` or `offline_rules`). |
| `POST` | `/speak` | Request: `{"message":"...","language":"en"}`; maximum 5000 characters. Returns MP3 audio; returns 503 when TTS is disabled or unavailable. |
| `POST` | `/extract-message-from-image` | Multipart image field `file` (maximum 8 MB); response `{"text":"..."}`. |
| `POST` | `/reports` | Request: `{"snippet":"...","verdict":"scam","category":"other"}`. Snippet maximum 200 characters; verdict is `scam`, `suspicious`, or `safe`; category is a known pattern id or `other`. Returns `{"count":N}`. |
| `GET` | `/reports?limit=5` | Recent reports, newest first; limit is 1–50. |
| `GET` | `/reports/summary` | Counts by category for the last seven days: `{"categories":[...],"total":N}`. |

## Tests

```bash
cd backend
python -m pytest -q tests
```

The test configuration removes provider keys and mocks external translation
and network calls, so results do not depend on local credentials or internet
access.

## Phone number web verification

When `TAVILY_API_KEY` is set and `ENABLE_WEB_VERIFY` is enabled, the pipeline extracts phone numbers from the
message (up to 2) and searches the live web for public scam/fraud reports
about each number via [Tavily](https://tavily.com). If a number appears in
scam-report results, this is treated as strong evidence toward a scam verdict
and a red flag is added. This complements the local knowledge base (which
catches scam **patterns**) with real-time, number-specific intelligence
(which catches known scam **numbers**).

- If `TAVILY_API_KEY` is not set or `ENABLE_WEB_VERIFY=false`, this feature
  no-ops — the app
  works exactly as before.
- Searches use `search_depth="basic"` for speed; a Tavily failure or timeout
  never crashes `/analyze` (gracefully degrades to `checked: False`).
- The pipeline graph is: `retrieve → web_verify → reason → format`.

## Optional labeled SMS retrieval

Set `SMS_FRAUD_DATASET_PATH` to a local JSONL file to enable retrieval from
explicitly labeled rows. The loader uses only non-empty `message` values with
`label` equal to `fraud` or `legit`; unlabeled, empty, over-5,000-character,
duplicate, and conflicting rows are excluded. It ignores `explanation`,
`enhanced_prompt`, and `enhanced_completion` because they are not verified
ground truth. Only close matches are used, and their labels are weak context:
a `legit` match cannot establish that a new message is safe, and a `fraud`
match alone cannot establish that it is a scam. The feature is optional and
the current behavior is unchanged when the path is unset.
For example, on Windows set `SMS_FRAUD_DATASET_PATH=D:\path\to\data.jsonl`
in `backend/.env`, then restart the backend.

## External network dependencies

Both `/speak` (gTTS) and Telugu translation (deep-translator) call external
Google-hosted endpoints over the internet. On a machine with no internet
access — or a network that blocks translate.google.com — they will fail.
This is expected behaviour, not a bug in the code; fallbacks exist for
exactly this case:

- Telugu translation fails safe: `translate.py` returns the English text
  unchanged on any error, so the app stays fully usable (English content
  instead of Telugu, never a crash).
- `/speak` returns HTTP 503 with a JSON body. The frontend then falls back
  to the browser's built-in speech synthesis, and if no matching-language
  voice exists, to a short inline note pointing at the written explanation.

## Real vs. placeholder

| Component             | What it actually is                                  | Production upgrade          |
|-----------------------|------------------------------------------------------|-----------------------------|
| Retrieval             | TF-IDF over curated patterns; optional local labeled-SMS hints | Vector DB (e.g. pgvector, Qdrant) with embeddings |
| Knowledge base        | Static in-code list of curated patterns              | Managed, versioned dataset with admin UI |
| Verdicts (no key set) | Deterministic offline rules with a safety floor       | Groq LLM when `GROQ_API_KEY` is set |
| Community reports     | In-memory Python list (lost on restart)              | PostgreSQL + rate limiting  |
| CORS                  | Explicit `CORS_ORIGINS` allowlist; wildcard rejected  | Configure deployed frontend origins |