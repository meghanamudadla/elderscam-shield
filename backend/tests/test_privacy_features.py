import sys
from types import SimpleNamespace

import pytest

from app import llm, main, ocr_extract, web_verify


def test_feature_flags_default_to_enabled_and_fail_closed(monkeypatch):
    from app.config import feature_enabled

    monkeypatch.delenv("ENABLE_WEB_VERIFY", raising=False)
    assert feature_enabled("ENABLE_WEB_VERIFY") is True

    monkeypatch.setenv("ENABLE_WEB_VERIFY", "not-a-boolean")
    assert feature_enabled("ENABLE_WEB_VERIFY") is False


def test_web_verification_can_be_disabled(monkeypatch):
    calls = []

    class FakeTavilyClient:
        def __init__(self, api_key):
            calls.append(api_key)

        def search(self, **kwargs):
            return {"results": []}

    monkeypatch.setenv("ENABLE_WEB_VERIFY", "false")
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setitem(sys.modules, "tavily", SimpleNamespace(TavilyClient=FakeTavilyClient))

    result = web_verify.check_number_reputation("+911234567890")

    assert result["checked"] is False
    assert calls == []


def test_vision_can_be_disabled_while_ocr_fallback_remains_available(monkeypatch):
    vision_calls = []
    monkeypatch.setenv("ENABLE_VISION", "false")
    monkeypatch.setenv("ENABLE_OCRSPACE", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        main,
        "_generate_with_gemini",
        lambda *args: vision_calls.append(args) or "Vision result",
    )
    monkeypatch.setattr(ocr_extract, "extract_raw_text", lambda *args: "OCR result")
    monkeypatch.setattr(llm, "filter_real_message", lambda text: text)

    result = main._extract_message(b"image-bytes", "message.png", "image/png")

    assert result == {"text": "OCR result"}
    assert vision_calls == []


def test_ocr_space_can_be_disabled_without_network_access(monkeypatch):
    monkeypatch.setenv("ENABLE_OCRSPACE", "false")
    monkeypatch.setenv("OCRSPACE_API_KEY", "test-key")

    with pytest.raises(RuntimeError, match="disabled by configuration"):
        ocr_extract.extract_raw_text(b"image-bytes", "message.png")


def test_tts_can_be_disabled_without_calling_provider(client, monkeypatch):
    calls = []

    class FakeTTS:
        def __init__(self, *args, **kwargs):
            calls.append((args, kwargs))

    monkeypatch.setenv("ENABLE_TTS", "false")
    monkeypatch.setitem(sys.modules, "gtts", SimpleNamespace(gTTS=FakeTTS))

    response = client.post("/speak", json={"message": "Read this", "language": "en"})

    assert response.status_code == 503
    assert "disabled" in response.json()["detail"].lower()
    assert calls == []


def test_raw_message_text_is_not_logged_on_model_failure(monkeypatch, caplog):
    raw_message = "private-message-sentinel-87243"
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(
        llm,
        "_groq_verdict",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError(raw_message)),
    )

    with caplog.at_level("WARNING", logger="app.llm"):
        llm.get_verdict(raw_message, [], "en")

    assert raw_message not in caplog.text
