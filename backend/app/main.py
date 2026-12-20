"""Scam Shield API.

Run:  uvicorn app.main:app --reload   (from backend/)
"""

import datetime as dt
import io
import logging
import os
import re
import threading
import time
import warnings
from collections import deque
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from PIL import Image, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from .langgraph_pipeline import run_pipeline
from .config import feature_enabled
from .schemas import AnalyzeRequest, ReportIn, VerdictResponse
from .translate import TranslationError, translate_text

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _docs_urls(app_env: str | None = None) -> dict[str, str | None]:
    if (app_env or os.getenv("APP_ENV", "development")).lower() == "production":
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "openapi_url": "/openapi.json",
    }


def _cors_origins() -> list[str]:
    configured = os.getenv("CORS_ORIGINS") or (
        "http://localhost:5173,http://localhost:8080"
    )
    origins = [origin.strip() for origin in configured.split(",") if origin.strip()]
    if not origins or "*" in origins:
        raise ValueError("CORS_ORIGINS must contain explicit origins and cannot include '*'")
    return origins


def translation_self_test() -> None:
    """Run an optional translation probe without logging message contents."""
    test_text = "This is a scam message asking for money."
    try:
        translated = translate_text(test_text, "te")
        telugu_chars = sum(1 for ch in translated if 0x0C00 <= ord(ch) <= 0x0C7F)
        if telugu_chars > 0:
            logger.info("Translation self-test passed (%d Telugu characters).", telugu_chars)
        else:
            logger.warning("Translation self-test returned no Telugu characters.")
    except TranslationError:
        logger.error(
            "Translation self-test FAILED - all backends unreachable. Telugu "
            "requests will show English until this is fixed."
        )
    except Exception as exc:
        logger.error("Translation self-test failed (%s).", type(exc).__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.getenv("TRANSLATION_SELF_TEST", "").lower() in {"1", "true", "yes"}:
        threading.Thread(target=translation_self_test, daemon=True).start()
    yield


app = FastAPI(
    title="Scam Shield",
    version="1.0.0",
    lifespan=lifespan,
    **_docs_urls(),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

RATE_LIMIT_RULES = {
    "/analyze": (30, 60),
    "/speak": (10, 60),
    "/extract-message-from-image": (10, 60),
    "/reports": (10, 60),
}
_RATE_LIMIT_BUCKETS: dict[tuple[str, str], deque[float]] = {}
_RATE_LIMIT_LOCK = threading.Lock()
_RATE_LIMIT_MAX_CLIENTS = 10000

REPORTS: deque[dict] = deque(maxlen=5000)
_REPORTS_LOCK = threading.Lock()

_REPORT_REDACTION = "[redacted]"
_URL_RE = re.compile(
    r"\b(?:https?://|www\.)[^\s<>]+|"
    r"\b(?:[a-z0-9-]+\.)+(?:com|in|org|net|co|io|gov|edu)\b(?:/[^\s<>]*)?",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?91[\s().-]?)?[6-9](?:[\s().-]?\d){9}(?!\w)"
)
_DIGIT_RUN_RE = re.compile(r"\d+")
def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def rate_limit_requests(request: Request, call_next):
    rule = RATE_LIMIT_RULES.get(request.url.path)
    if request.method == "POST" and rule:
        limit, window_seconds = rule
        now = time.monotonic()
        key = (request.url.path, _client_ip(request))
        cutoff = now - window_seconds
        with _RATE_LIMIT_LOCK:
            bucket = _RATE_LIMIT_BUCKETS.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(bucket[0] + window_seconds - now + 0.999))
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests. Please try again later."},
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)
            if len(_RATE_LIMIT_BUCKETS) > _RATE_LIMIT_MAX_CLIENTS:
                oldest_key = next(iter(_RATE_LIMIT_BUCKETS))
                if oldest_key != key:
                    _RATE_LIMIT_BUCKETS.pop(oldest_key, None)

    return await call_next(request)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/analyze", response_model=VerdictResponse)
def analyze(req: AnalyzeRequest) -> dict:
    message = req.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message must not be empty")
    return run_pipeline(message, req.language)


class SpeakRequest(BaseModel):
    message: str = Field(..., max_length=5000, description="The text to read aloud")
    language: Literal["en", "te"] = Field(
        "en", description='Spoken language: "en" or "te"'
    )


def _split_speech_text(text: str, max_length: int = 500) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + max_length, len(text))
        if end < len(text):
            last_space = text.rfind(" ", start, end)
            if last_space >= start:
                end = last_space + 1
        chunks.append(text[start:end])
        start = end
    return chunks


@app.post("/speak")
def speak(req: SpeakRequest) -> Response:
    """Text-to-speech via gTTS (a Google-hosted endpoint).

    Returns the MP3 bytes so the frontend can play the written explanation
    aloud. gTTS requires internet access; on any failure (network blocked,
    quota, etc.) a 503 JSON body is returned so the frontend knows the
    service is *temporarily unavailable* rather than broken, and can fall
    back to browser speech synthesis.
    """
    text = req.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message must not be empty")
    if not feature_enabled("ENABLE_TTS"):
        raise HTTPException(
            status_code=503,
            detail="Speech synthesis is disabled by configuration.",
        )
    try:
        from gtts import gTTS  # imported lazily so the server boots without it

        buf = io.BytesIO()
        for chunk in _split_speech_text(text):
            gTTS(text=chunk, lang=req.language).write_to_fp(buf)
        return Response(content=buf.getvalue(), media_type="audio/mpeg")
    except Exception as exc:
        logger.warning("TTS failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail=(
                "Speech synthesis is temporarily unavailable — this usually "
                "means a network connectivity issue. Please try again later."
            ),
        ) from exc


@app.post("/reports")
def create_report(report: ReportIn) -> dict:
    stored = {
        "snippet": _redact_report_snippet(report.snippet),
        "verdict": report.verdict,
        "category": report.category,
        "reported_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    with _REPORTS_LOCK:
        if not any(
            (entry["snippet"], entry["verdict"], entry["category"])
            == (stored["snippet"], stored["verdict"], stored["category"])
            for entry in REPORTS
        ):
            REPORTS.append(stored)
        return {"count": len(REPORTS)}


def _redact_report_snippet(snippet: str) -> str:
    redacted = _URL_RE.sub(_REPORT_REDACTION, snippet)
    redacted = _EMAIL_RE.sub(_REPORT_REDACTION, redacted)
    redacted = _PHONE_RE.sub(_REPORT_REDACTION, redacted)
    redacted = _DIGIT_RUN_RE.sub(_REPORT_REDACTION, redacted)
    return redacted


@app.get("/reports")
def list_reports(limit: int = Query(5, ge=1, le=50)) -> list[dict]:
    with _REPORTS_LOCK:
        return list(REPORTS)[-limit:][::-1]


@app.get("/reports/summary")
def reports_summary() -> dict:
    """Count reports grouped by category, most frequent first.

    Response shape: {"categories": [{"category": "...", "count": N}, ...], "total": M}
    """
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)
    with _REPORTS_LOCK:
        current_reports = list(REPORTS)
    counts: dict[str, int] = {}
    for report in current_reports:
        try:
            reported_at = dt.datetime.fromisoformat(
                report["reported_at"].replace("Z", "+00:00")
            )
            if reported_at.tzinfo is None:
                reported_at = reported_at.replace(tzinfo=dt.timezone.utc)
            if reported_at < cutoff:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        category = report.get("category") or "other"
        counts[category] = counts.get(category, 0) + 1
    categories = sorted(
        ({"category": category, "count": count} for category, count in counts.items()),
        key=lambda item: item["count"],
        reverse=True,
    )
    return {"categories": categories, "total": sum(counts.values())}


# ---------------------------------------------------------------------------
# Vision-based message extraction from a screenshot (primary path).
#
# OCR (Tesseract) only recognizes pixel patterns, so it cannot tell a chat
# bubble apart from a fraud-warning banner or status-bar chrome, and it keeps
# polluting the extracted text with app UI noise. A vision-capable LLM
# understands layout and context, so it extracts ONLY the real message.
#
# This endpoint is meant to be tried FIRST by the frontend; if it fails (no
# API key, no network, or any API error) it returns a clear non-OK error so
# the frontend can fall back to the existing client-side Tesseract pipeline.
#
# Retry logic: transient failures (503, 504, 502, 500, timeout, 429) are retried
# up to 3 times with exponential backoff (1s, 2s). Non-transient errors
# (400, 401, 403, 404) fail immediately.
# ---------------------------------------------------------------------------

# Gemini 3.8 Flash is the current supported multimodal Flash model.
VISION_MODEL = os.getenv("GEMINI_VISION_MODEL", "gemini-3.8-flash")

VISION_SYSTEM_PROMPT = (
    "You are a text extractor for a scam-detection app. "
    "This is a screenshot from a phone — it could be an SMS app, WhatsApp, "
    "a missed-call screen, a caller-ID app (like Truecaller), or any other "
    "messaging or telephony app on Android or iOS.\n\n"
    "Your job: extract ALL text that was actually communicated to the phone "
    "owner — the real message body. This INCLUDES:\n"
    "- The full body text of every SMS or chat bubble, top to bottom\n"
    "- The sender's phone number or name if it is shown (it could be an "
    "unknown number like +91-XXXXXXXXXX, which IS relevant for scam detection)\n"
    "- Any URL or link text visible in the message\n"
    "- Any amount, account number, OTP, or reference number in the message\n\n"
    "EXCLUDE (do NOT copy these):\n"
    "- App UI chrome: navigation bars, back buttons, menu icons\n"
    "- Encryption/security banners (e.g. 'Messages are end-to-end encrypted')\n"
    "- Truecaller/caller-ID fraud warnings or 'Reported as spam' banners "
    "(these are app-generated, NOT the message content)\n"
    "- Delivery/read receipts (Delivered, Read, Seen)\n"
    "- Timestamps and dates\n"
    "- Phone status bar (battery, signal, time)\n"
    "- Your own outgoing message bubbles\n\n"
    "If there are multiple incoming message bubbles, join them in reading order "
    "(top to bottom) with a blank line between each bubble.\n\n"
    "Return ONLY the extracted text — no commentary, no quotation marks, "
    "no explanation of what you included or excluded. "
    "If you cannot find any message text at all, return exactly: [NO_TEXT_FOUND]"
)

VISION_MAX_ATTEMPTS = 3
VISION_BASE_DELAY_S = 1.0
VISION_TRANSIENT_STATUSES = {429, 500, 502, 503, 504}
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000


def _http_status_code(exc: Exception) -> int | None:
    status_code = getattr(exc, "status_code", None)
    if status_code is None:
        status_code = getattr(exc, "code", None)
    if status_code is None:
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
    return status_code if isinstance(status_code, int) else None


def _is_transient_failure(exc: Exception) -> bool:
    """Retry only transport failures and explicitly retryable HTTP statuses."""
    if _http_status_code(exc) in VISION_TRANSIENT_STATUSES:
        return True
    return type(exc).__name__ in {
        "Timeout",
        "TimeoutException",
        "ConnectError",
        "ConnectTimeout",
        "ReadTimeout",
        "WriteTimeout",
        "PoolTimeout",
        "ConnectionError",
    }


def _verify_image(raw_bytes: bytes, declared_mime: str) -> str:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw_bytes)) as image:
                image_format = image.format
                if image.width * image.height > MAX_IMAGE_PIXELS:
                    raise HTTPException(status_code=400, detail="Image dimensions are too large.")
                image.verify()
    except HTTPException:
        raise
    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        UnidentifiedImageError,
        OSError,
        ValueError,
    ) as exc:
        raise HTTPException(
            status_code=400, detail="The uploaded file is not a valid image."
        ) from exc

    actual_mime = Image.MIME.get(image_format or "")
    aliases = {"image/jpg": "image/jpeg"}
    if not actual_mime or aliases.get(declared_mime, declared_mime) != actual_mime:
        raise HTTPException(
            status_code=400, detail="The image content does not match its declared type."
        )
    return actual_mime


async def _read_limited_upload(file: UploadFile) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Image uploads must be 8 MB or smaller.")
        chunks.append(chunk)
    if not size:
        raise HTTPException(status_code=400, detail="The uploaded image was empty.")
    return b"".join(chunks)


def _generate_with_gemini(raw_bytes: bytes, mime: str, api_key: str) -> str:
    from google import genai

    client = genai.Client(api_key=api_key)
    try:
        response = client.models.generate_content(
            model=VISION_MODEL,
            contents=[
                {
                    "role": "user",
                    "parts": [
                        {"text": "Extract only the message text from this screenshot."},
                        {
                            "inline_data": {
                                "mime_type": mime,
                                "data": raw_bytes,
                            }
                        },
                    ],
                }
            ],
            config={
                "system_instruction": VISION_SYSTEM_PROMPT,
                "temperature": 0.1,
                "max_output_tokens": 1024,
            },
        )
    finally:
        client.close()

    text = (response.text or "").strip()
    if not text or text == "[NO_TEXT_FOUND]":
        raise ValueError("No message text found in image.")
    return text


def _extract_message(raw_bytes: bytes, filename: str, mime: str) -> dict:
    api_key = os.environ.get("GEMINI_API_KEY")
    if feature_enabled("ENABLE_VISION") and api_key:
        for attempt in range(1, VISION_MAX_ATTEMPTS + 1):
            try:
                text = _generate_with_gemini(raw_bytes, mime, api_key)
                logger.info("Vision extraction succeeded on attempt %d.", attempt)
                return {"text": text}
            except Exception as exc:
                transient = _is_transient_failure(exc)
                logger.warning(
                    "Vision attempt %d/%d failed (%s, HTTP %s).",
                    attempt,
                    VISION_MAX_ATTEMPTS,
                    type(exc).__name__,
                    _http_status_code(exc),
                )
                if not transient or attempt >= VISION_MAX_ATTEMPTS:
                    break
                time.sleep(VISION_BASE_DELAY_S * attempt)
    else:
        logger.info("Gemini vision is disabled or not configured; trying OCR fallback.")

    try:
        from .ocr_extract import extract_raw_text
        from .llm import filter_real_message

        raw_ocr = extract_raw_text(raw_bytes, filename)
        if not raw_ocr:
            raise RuntimeError("OCR returned no text.")
        cleaned = filter_real_message(raw_ocr) or raw_ocr
        return {"text": cleaned}
    except Exception as exc:
        logger.error("OCR fallback failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail=(
                "Screenshot extraction is unavailable. "
                "The app will fall back to on-device OCR."
            ),
        ) from None


@app.post("/extract-message-from-image")
async def extract_message_from_image(file: UploadFile = File(...)) -> dict:
    """Extract just the actual message text from a screenshot.

    Fallback order:
      1. Gemini vision (best — reads pixels AND understands context in one step)
      2. OCR.space raw OCR → Groq semantic filter (good — two specialized steps)
      3. 503 → client-side Tesseract.js (last resort)
    """
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Please upload an image file.")

    raw_bytes = await _read_limited_upload(file)
    mime = _verify_image(raw_bytes, file.content_type)
    filename = file.filename or "image.png"
    return await run_in_threadpool(_extract_message, raw_bytes, filename, mime)