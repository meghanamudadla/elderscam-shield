import ast
import base64
import datetime as dt
from collections import deque
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def test_analyze_request_validates_message_length_and_language(client):
    too_long = client.post(
        "/analyze", json={"message": "x" * 5001, "language": "en"}
    )
    unsupported_language = client.post(
        "/analyze", json={"message": "A message", "language": "hi"}
    )

    assert too_long.status_code == 422
    assert unsupported_language.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"snippet": "Text", "verdict": "maybe", "category": "other"},
        {"snippet": "Text", "verdict": "scam", "category": "not-a-pattern"},
    ],
)
def test_report_rejects_unknown_verdict_or_category(client, payload):
    assert client.post("/reports", json=payload).status_code == 422


def test_reports_redact_personal_data_before_storage(client):
    snippet = (
        "Call +91 98765 43210 or email person@example.com. "
        "Visit https://example.com/pay?id=123456."
    )
    response = client.post(
        "/reports",
        json={"snippet": snippet, "verdict": "scam", "category": "other"},
    )

    assert response.status_code == 200
    stored = client.get("/reports").json()[0]["snippet"]
    assert "98765" not in stored
    assert "person@example.com" not in stored
    assert "https://example.com" not in stored
    assert "123456" not in stored


def test_reports_are_bounded_and_duplicate_reports_are_suppressed(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "REPORTS", deque(maxlen=2))
    payload = {"snippet": "OTP 123456 from sender", "verdict": "scam", "category": "other"}

    first = client.post("/reports", json=payload)
    duplicate = client.post("/reports", json=payload)
    client.post(
        "/reports",
        json={"snippet": "Different report", "verdict": "scam", "category": "other"},
    )
    client.post(
        "/reports",
        json={"snippet": "Third report", "verdict": "scam", "category": "other"},
    )

    assert first.json()["count"] == duplicate.json()["count"] == 1
    assert len(main.REPORTS) == 2
    assert len(client.get("/reports").json()) == 2


def test_report_submissions_are_rate_limited_per_ip(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "RATE_LIMIT_RULES", {"/reports": (1, 60)}, raising=False)
    buckets = getattr(main, "_RATE_LIMIT_BUCKETS", None)
    if buckets is not None:
        buckets.clear()
    payload = {"snippet": "Report this sender", "verdict": "scam", "category": "other"}

    assert client.post("/reports", json=payload).status_code == 200
    response = client.post("/reports", json=payload)

    assert response.status_code == 429


def test_report_summary_only_counts_the_last_seven_days(client):
    from app import main

    now = dt.datetime.now(dt.timezone.utc)
    main.REPORTS.append(
        {
            "snippet": "Recent",
            "verdict": "scam",
            "category": "otp-upi-phishing",
            "reported_at": now.isoformat(),
        }
    )
    main.REPORTS.append(
        {
            "snippet": "Old",
            "verdict": "scam",
            "category": "other",
            "reported_at": (now - dt.timedelta(days=8)).isoformat(),
        }
    )

    assert client.get("/reports/summary").json() == {
        "categories": [{"category": "otp-upi-phishing", "count": 1}],
        "total": 1,
    }


@pytest.mark.parametrize(
    ("path", "method"),
    [
        ("/analyze", "json"),
        ("/speak", "json"),
        ("/extract-message-from-image", "image"),
    ],
)
def test_expensive_endpoints_are_rate_limited_per_client(
    client, monkeypatch, mock_gtts, path, method
):
    from app import main, ocr_extract

    monkeypatch.setattr(main, "RATE_LIMIT_RULES", {path: (1, 60)}, raising=False)
    buckets = getattr(main, "_RATE_LIMIT_BUCKETS", None)
    if buckets is not None:
        buckets.clear()
    monkeypatch.setattr(
        main,
        "run_pipeline",
        lambda message, language: {
            "verdict": "suspicious",
            "confidence": 50,
            "reasoning": "Verify this message.",
            "red_flags": [],
            "advice": ["Verify independently."],
            "matched_patterns": [],
            "source": "offline_rules",
        },
    )
    monkeypatch.setattr(
        ocr_extract, "extract_raw_text", lambda raw_bytes, filename: "OCR text"
    )

    def request():
        if method == "json":
            body = {"message": "Hello", "language": "en"}
            if path == "/speak":
                return client.post(path, json=body)
            return client.post(path, json=body)
        return client.post(
            path,
            files={
                "file": (
                    "message.gif",
                    base64.b64decode("R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="),
                    "image/gif",
                )
            },
        )

    assert request().status_code == 200
    limited = request()
    assert limited.status_code == 429
    assert limited.headers["retry-after"]


def test_rate_limit_uses_client_ip_not_a_shared_proxy_address(client, monkeypatch):
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    from app import main

    monkeypatch.setattr(main, "RATE_LIMIT_RULES", {"/analyze": (1, 60)}, raising=False)
    buckets = getattr(main, "_RATE_LIMIT_BUCKETS", None)
    if buckets is not None:
        buckets.clear()
    monkeypatch.setattr(
        main,
        "run_pipeline",
        lambda message, language: {
            "verdict": "safe",
            "confidence": 90,
            "reasoning": "Routine message.",
            "red_flags": [],
            "advice": ["No action needed."],
            "matched_patterns": [],
            "source": "offline_rules",
        },
    )
    proxy_client = TestClient(ProxyHeadersMiddleware(main.app, trusted_hosts="*"))

    def analyze_with_ip(ip):
        return proxy_client.post(
            "/analyze",
            json={"message": "Message", "language": "en"},
            headers={"X-Forwarded-For": ip},
        )

    assert analyze_with_ip("198.51.100.1").status_code == 200
    assert analyze_with_ip("198.51.100.1").status_code == 429
    assert analyze_with_ip("198.51.100.7").status_code == 200


def test_image_upload_checks_actual_image_bytes(client):
    response = client.post(
        "/extract-message-from-image",
        files={"file": ("message.png", b"not an image", "image/png")},
    )

    assert response.status_code == 400


def test_image_upload_is_limited_while_reading(client):
    response = client.post(
        "/extract-message-from-image",
        files={
            "file": (
                "large.png",
                b"x" * (8 * 1024 * 1024 + 1),
                "image/png",
            )
        },
    )

    assert response.status_code == 413


def test_gemini_vision_uses_sdk_key_not_url(monkeypatch, client, caplog):
    import google
    from types import SimpleNamespace

    from app import main

    calls = {}

    class FakeClient:
        def __init__(self, api_key):
            calls["api_key"] = api_key
            self.models = SimpleNamespace(generate_content=self.generate_content)

        def generate_content(self, **kwargs):
            calls["request"] = kwargs
            return SimpleNamespace(text="Extracted message")

        def close(self):
            pass

    monkeypatch.setattr(
        google, "genai", SimpleNamespace(Client=FakeClient), raising=False
    )
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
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
    assert calls["api_key"] == "fake-test-key"
    assert "fake-test-key" not in str(calls["request"])
    assert response.json() == {"text": "Extracted message"}
    assert "fake-test-key" not in caplog.text


def test_gemini_key_is_not_exposed_in_failure_response_or_logs(
    monkeypatch, client, caplog
):
    from app import main, ocr_extract

    secret = "gemini-secret-sentinel"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    monkeypatch.setattr(
        main,
        "_generate_with_gemini",
        lambda *args: (_ for _ in ()).throw(RuntimeError(secret)),
    )
    monkeypatch.setattr(
        ocr_extract,
        "extract_raw_text",
        lambda *args: (_ for _ in ()).throw(RuntimeError(secret)),
    )
    caplog.set_level("WARNING")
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

    assert response.status_code == 503
    assert secret not in response.text
    assert secret not in caplog.text


def test_standalone_gemini_diagnostic_keeps_key_out_of_url_and_output():
    script_path = Path(__file__).parents[1] / "test_gemini_direct.py"
    tree = ast.parse(script_path.read_text(encoding="utf-8"))
    post_call = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "post"
    )
    keywords = {keyword.arg: keyword.value for keyword in post_call.keywords}

    assert "params" not in keywords
    header_pairs = zip(keywords["headers"].keys, keywords["headers"].values)
    assert any(
        isinstance(key, ast.Constant)
        and key.value == "x-goog-api-key"
        and isinstance(value, ast.Name)
        and value.id == "api_key"
        for key, value in header_pairs
    )
    print_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "print"
    ]
    assert all("api_key" not in ast.dump(call) for call in print_calls)
    assert all("resp.text" not in ast.dump(call) for call in print_calls)


def test_gemini_retry_uses_http_status_not_exception_text():
    from app.main import _is_transient_failure

    class StatusFailure(Exception):
        pass

    class HttpFailure(Exception):
        status_code = 503

    assert not _is_transient_failure(StatusFailure("a request mentioned 503"))
    assert _is_transient_failure(HttpFailure("temporary failure"))


def test_cors_origins_have_explicit_non_wildcard_defaults():
    from app.main import _cors_origins

    origins = _cors_origins()

    assert origins
    assert "*" not in origins


def test_production_docs_are_disabled():
    from app.main import _docs_urls

    assert _docs_urls("production") == {
        "docs_url": None,
        "redoc_url": None,
        "openapi_url": None,
    }
