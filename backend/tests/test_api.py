import base64
import sys
from types import SimpleNamespace


def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_analyze_returns_verdict_shape(client, monkeypatch):
    from app import main

    monkeypatch.setattr(
        main,
        "run_pipeline",
        lambda message, language: {
            "verdict": "suspicious",
            "confidence": 72,
            "reasoning": "A test explanation.",
            "red_flags": ["A test warning."],
            "advice": ["Pause and verify."],
            "matched_patterns": ["test-pattern"],
        },
    )

    response = client.post(
        "/analyze",
        json={"message": "Please review this message", "language": "en"},
    )

    assert response.status_code == 200
    assert response.json()["verdict"] == "suspicious"
    assert response.json()["matched_patterns"] == ["test-pattern"]


def test_speak_returns_audio(client, mock_gtts):
    response = client.post("/speak", json={"message": "Hello", "language": "en"})

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == b"mock-mp3"


def test_speak_splits_long_text_without_truncating(client, monkeypatch):
    spoken_chunks = []

    class FakeTTS:
        def __init__(self, text, lang):
            spoken_chunks.append(text)

        def write_to_fp(self, buffer):
            buffer.write(spoken_chunks[-1].encode())

    monkeypatch.setitem(sys.modules, "gtts", SimpleNamespace(gTTS=FakeTTS))
    message = " ".join(f"Advice{index}" for index in range(120))

    response = client.post(
        "/speak",
        json={"message": message, "language": "en"},
    )

    assert response.status_code == 200
    assert len(spoken_chunks) > 1
    assert max(map(len, spoken_chunks)) <= 500
    assert "".join(spoken_chunks) == message
    assert response.content == message.encode()


def test_report_create_list_and_summary(client):
    create_response = client.post(
        "/reports",
        json={
            "snippet": "A sample message",
            "verdict": "scam",
            "category": "otp-upi-phishing",
        },
    )

    assert create_response.status_code == 200
    assert create_response.json() == {"count": 1}
    assert client.get("/reports").json()[0]["snippet"] == "A sample message"
    assert client.get("/reports/summary").json() == {
        "categories": [{"category": "otp-upi-phishing", "count": 1}],
        "total": 1,
    }


def test_extract_message_from_image_uses_mocked_ocr(client, monkeypatch):
    from app import ocr_extract, llm

    monkeypatch.setattr(
        ocr_extract, "extract_raw_text", lambda raw_bytes, filename: "Text from image"
    )
    monkeypatch.setattr(llm, "filter_real_message", lambda text: text)

    response = client.post(
        "/extract-message-from-image",
        files={
            "file": (
                "message.gif",
                base64.b64decode("R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="),
                "image/gif",
            )
        },
    )

    assert response.status_code == 200
    assert response.json() == {"text": "Text from image"}
