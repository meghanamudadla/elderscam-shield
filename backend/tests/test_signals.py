import csv
import re
from pathlib import Path

import pytest
import yaml

from app.llm import _ADVICE_EN, _apply_safety_floor
from app.signal_matching import load_signal_catalog, match_signals
from app.signal_review import export_te_signals, import_te_signals


BACKEND_DIR = Path(__file__).resolve().parents[1]
TYPOLOGY_DIR = BACKEND_DIR / "kb" / "typologies"
REQUIRED_SIGNAL_IDS = {
    "otp_request",
    "upi_pin_request",
    "remote_access_app",
    "qr_or_collect_to_receive_money",
    "arrest_or_legal_threat",
    "authority_impersonation",
    "account_block_threat",
    "urgency_deadline",
    "payment_demand",
    "advance_fee",
    "prize_or_lottery_claim",
    "job_or_task_earning_offer",
    "guaranteed_returns",
    "apk_or_unknown_app_install",
    "suspicious_short_link",
    "family_emergency_money_request",
    "secrecy_request",
    "number_disconnection_threat",
}


def test_signal_catalog_schema_and_safe_phrase_constraints():
    signals = load_signal_catalog()
    ids = {signal["id"] for signal in signals}

    assert REQUIRED_SIGNAL_IDS <= ids
    assert len(ids) == len(signals)

    phone = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d(?:[\s-]?\d){8}\b")
    url = re.compile(r"(?:https?://|www\.|(?:[\w-]+\.)+(?:com|in|org|net|invalid)\b)", re.I)
    upi_id = re.compile(r"\b[\w.-]{2,}@[a-z][\w.-]{1,}\b", re.I)

    for signal in signals:
        assert {"id", "name", "description", "phrases", "weight", "status"} <= signal.keys()
        assert signal["weight"] in {"low", "medium", "high"}
        assert signal["status"] in {"provisional", "reviewed"}
        assert set(signal["phrases"]) == {"en", "te"}
        for language, phrases in signal["phrases"].items():
            assert phrases
            for phrase in phrases:
                assert 2 <= len(phrase.split()) <= 8
                assert not phone.search(phrase)
                assert not url.search(phrase)
                assert not upi_id.search(phrase)
                if language == "te":
                    assert re.search(r"[\u0c00-\u0c7f]", phrase)
                    assert not re.search(r"[A-Za-z0-9\ufffd]", phrase)


def test_every_typology_has_two_valid_signal_links():
    signal_ids = {signal["id"] for signal in load_signal_catalog()}
    for path in TYPOLOGY_DIR.glob("*.yaml"):
        typology = yaml.safe_load(path.read_text(encoding="utf-8"))
        required = typology.get("required", [])
        supporting = typology.get("supporting", [])

        assert isinstance(required, list), f"{typology['id']}: required must be a list"
        assert isinstance(supporting, list), f"{typology['id']}: supporting must be a list"
        assert len(set(required + supporting)) >= 2, (
            f"{typology['id']}: needs at least two linked signals"
        )
        assert set(required + supporting) <= signal_ids, (
            f"{typology['id']}: references an unknown signal"
        )


def test_matching_normalizes_case_whitespace_and_zero_width_but_not_substrings():
    matched = match_signals("Please SHARE\t your\u200b OTP now.", "en")

    assert "otp_request" in {signal["id"] for signal in matched}
    assert match_signals(
        "The company was wonderful about shipping the chairs.", "en"
    ) == []
    assert match_signals("Please share your OTPs now.", "en") == []


def test_matching_handles_telugu_script_tokens():
    signal = next(
        item
        for item in load_signal_catalog()
        if item["id"] == "otp_request"
    )
    phrase = signal["phrases"]["te"][0]

    assert "otp_request" in {
        item["id"] for item in match_signals(f"దయచేసి {phrase}", "te")
    }


@pytest.mark.parametrize(
    "phrase",
    [
        "tell me your OTP",
        "enter your UPI PIN",
        "install remote access app",
        "scan QR to receive money",
    ],
)
def test_critical_provisional_signals_never_allow_safe_verdict(phrase):
    result = {
        "verdict": "safe",
        "confidence": 90,
        "reasoning": "Model output.",
        "red_flags": [],
        "advice": _ADVICE_EN["safe"],
    }

    guarded = _apply_safety_floor(
        phrase,
        result,
        [],
        no_confident_match=False,
    )

    assert guarded["verdict"] in {"suspicious", "scam"}


def test_two_high_signals_raise_verdict_to_scam():
    result = {
        "verdict": "safe",
        "confidence": 60,
        "reasoning": "Model output.",
        "red_flags": [],
        "advice": _ADVICE_EN["safe"],
    }

    guarded = _apply_safety_floor(
        "posing as an official send payment immediately",
        result,
        [],
        no_confident_match=False,
    )

    assert guarded["verdict"] == "scam"


def test_safety_floor_preserves_specific_reasoning_and_adds_detected_relationship():
    specific_reason = (
        "The sender impersonates a bank officer and asks you to move your savings."
    )
    result = {
        "verdict": "scam",
        "confidence": 90,
        "reasoning": specific_reason,
        "red_flags": [],
        "advice": _ADVICE_EN["scam"],
    }

    guarded = _apply_safety_floor(
        "A bank officer says move your savings to a safe account immediately.",
        result,
        [],
        no_confident_match=False,
    )

    assert specific_reason in guarded["reasoning"]
    assert "move money to a so-called safe account" in guarded["reasoning"]


def test_provisional_signal_can_raise_risk_but_not_support_safe():
    result = {
        "verdict": "safe",
        "confidence": 80,
        "reasoning": "Model output.",
        "red_flags": [],
        "advice": _ADVICE_EN["safe"],
    }

    guarded = _apply_safety_floor(
        "act before deadline",
        result,
        [],
        no_confident_match=False,
    )

    assert guarded["verdict"] == "suspicious"
    assert "provisional" in guarded["reasoning"].lower()


def test_verdict_cache_separates_language_specific_signal_results(monkeypatch):
    import app.llm as llm

    with llm._VERDICT_CACHE_LOCK:
        llm._VERDICT_CACHE.clear()
    with llm._TRANSLATED_CACHE_LOCK:
        llm._TRANSLATED_CACHE.clear()

    def fake_floor(message, result, patterns, no_confident_match, language="en"):
        guarded = dict(result)
        guarded["verdict"] = "safe" if language == "en" else "suspicious"
        return guarded

    monkeypatch.setattr(llm, "_apply_safety_floor", fake_floor)
    monkeypatch.setattr(
        llm,
        "translate_verdict_payload",
        lambda fields, language, verdict: fields,
    )

    try:
        english = llm.get_verdict("same message", [], "en")
        telugu = llm.get_verdict("same message", [], "te")

        assert english["verdict"] == "safe"
        assert telugu["verdict"] == "suspicious"
    finally:
        with llm._VERDICT_CACHE_LOCK:
            llm._VERDICT_CACHE.clear()
        with llm._TRANSLATED_CACHE_LOCK:
            llm._TRANSLATED_CACHE.clear()


def test_telugu_review_csv_export_and_import(tmp_path):
    signals_path = tmp_path / "signals.yaml"
    review_dir = tmp_path / "review"
    fixture = {
        "signals": [
            {
                "id": "test-approved",
                "name": "Approved",
                "description": "Test item.",
                "phrases": {"en": ["share your OTP"], "te": ["ఓటీపీ చెప్పండి"]},
                "weight": "high",
                "status": "provisional",
            },
            {
                "id": "test-rejected",
                "name": "Rejected",
                "description": "Test item.",
                "phrases": {"en": ["pay the fee"], "te": ["ఫీజు చెల్లించండి"]},
                "weight": "medium",
                "status": "provisional",
            },
        ]
    }
    signals_path.write_text(
        yaml.safe_dump(fixture, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    batch_paths = export_te_signals(signals_path, review_dir, batch_size=1)
    assert [path.name for path in batch_paths] == [
        "te_signals_batch_001.csv",
        "te_signals_batch_002.csv",
    ]
    rows = []
    for batch_path in batch_paths:
        with batch_path.open(encoding="utf-8-sig", newline="") as stream:
            rows.extend(csv.DictReader(stream))
    assert list(rows[0]) == [
        "id",
        "signal",
        "phrase",
        "approved Y/N",
        "corrected_text",
        "notes",
    ]
    rows[0]["approved Y/N"] = "Y"
    rows[0]["corrected_text"] = "ఓటీపీ వివరాలు చెప్పండి"
    rows[1]["approved Y/N"] = "N"
    for batch_path, row in zip(batch_paths, rows):
        with batch_path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=row.keys())
            writer.writeheader()
            writer.writerow(row)

    result = import_te_signals(signals_path, review_dir)
    updated = yaml.safe_load(signals_path.read_text(encoding="utf-8"))
    by_id = {signal["id"]: signal for signal in updated["signals"]}

    assert result == {"approved": 1, "rejected": 1}
    assert by_id["test-approved"]["status"] == "reviewed"
    assert by_id["test-approved"]["phrases"]["te"] == ["ఓటీపీ వివరాలు చెప్పండి"]
    assert by_id["test-rejected"]["status"] == "provisional"
    assert by_id["test-rejected"]["phrases"]["te"] == []


def test_telugu_review_export_caps_batches_at_50_rows(tmp_path):
    signals_path = tmp_path / "signals.yaml"
    review_dir = tmp_path / "review"
    fixture = {
        "signals": [
            {
                "id": "test-signal",
                "name": "Test",
                "description": "Test item.",
                "phrases": {
                    "en": ["share your OTP"],
                    "te": ["ఓటీపీ వివరాలు"] * 51,
                },
                "weight": "high",
                "status": "provisional",
            }
        ]
    }
    signals_path.write_text(
        yaml.safe_dump(fixture, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    batch_paths = export_te_signals(signals_path, review_dir)
    batch_counts = []
    for batch_path in batch_paths:
        with batch_path.open(encoding="utf-8-sig", newline="") as stream:
            batch_counts.append(len(list(csv.DictReader(stream))))

    assert [path.name for path in batch_paths] == [
        "te_signals_batch_001.csv",
        "te_signals_batch_002.csv",
    ]
    assert batch_counts == [50, 1]


@pytest.mark.parametrize("corrected_text", ["OTP వివరాలు చెప్పండి", "ఓటీపీ� వివరాలు చెప్పండి"])
def test_telugu_review_import_rejects_mixed_or_broken_script(
    tmp_path, corrected_text
):
    signals_path = tmp_path / "signals.yaml"
    review_dir = tmp_path / "review"
    fixture = {
        "signals": [
            {
                "id": "test-signal",
                "name": "Test",
                "description": "Test item.",
                "phrases": {"en": ["share your OTP"], "te": ["ఓటీపీ చెప్పండి"]},
                "weight": "high",
                "status": "provisional",
            }
        ]
    }
    signals_path.write_text(
        yaml.safe_dump(fixture, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    batch_path = export_te_signals(signals_path, review_dir)[0]

    with batch_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows[0]["approved Y/N"] = "Y"
    rows[0]["corrected_text"] = corrected_text
    with batch_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(ValueError, match="invalid Telugu phrase"):
        import_te_signals(signals_path, batch_path)
