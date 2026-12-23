import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests
from fastapi.testclient import TestClient


for key in (
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "OCRSPACE_API_KEY",
    "TAVILY_API_KEY",
    "URLHAUS_AUTH_KEY",
    "SCAMSHIELD_OFFICIAL_DOMAINS",
    "SMS_FRAUD_DATASET_PATH",
):
    os.environ[key] = ""

for flag in (
    "ENABLE_WEB_VERIFY",
    "ENABLE_LINK_REPUTATION",
    "ENABLE_VISION",
    "ENABLE_OCRSPACE",
    "ENABLE_TTS",
):
    os.environ[flag] = "true"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import main, translate


@pytest.fixture(autouse=True)
def isolate_external_services(monkeypatch):
    def reject_network(*args, **kwargs):
        raise RuntimeError("Network access is disabled in tests")

    for method in ("get", "post", "put", "patch", "delete"):
        monkeypatch.setattr(requests, method, reject_network)
    monkeypatch.setattr(requests.sessions.Session, "request", reject_network)

    def reject_translation(*args, **kwargs):
        raise translate.TranslationError("Translation is disabled in tests")

    for backend_name in (
        "_gemini_translate",
        "_google_translate",
        "_mymemory_translate",
        "_gemini_translate_batch",
        "_groq_translate_batch",
        "_google_translate_batch",
    ):
        monkeypatch.setattr(translate, backend_name, reject_translation)

    main.REPORTS.clear()
    yield
    main.REPORTS.clear()


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def mock_gtts(monkeypatch):
    class FakeTTS:
        def __init__(self, text, lang):
            self.text = text
            self.lang = lang

        def write_to_fp(self, buffer):
            buffer.write(b"mock-mp3")

    monkeypatch.setitem(sys.modules, "gtts", SimpleNamespace(gTTS=FakeTTS))
