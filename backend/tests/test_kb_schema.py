import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from app.kb_data import validate_typologies
from app.llm import _apply_safety_floor, _mock_score, _mock_verdict, _ADVICE_EN
from app.retrieval import RetrievedPattern, SimpleRetriever


BACKEND_DIR = Path(__file__).resolve().parents[1]
TYPOLOGY_DIR = BACKEND_DIR / "kb" / "typologies"
REQUIRED_FIELDS = {
    "id",
    "name",
    "category",
    "tactics",
    "signals",
    "never_does",
    "advice",
    "report_to",
    "last_reviewed",
    "sources",
    "examples",
    "legacy",
}
VALID_CATEGORIES = {"scam", "legitimate"}
VALID_LANGUAGES = {"en", "te"}
VALID_CHANNELS = {"sms", "whatsapp", "call_transcript", "email", "unspecified"}
VALID_ORIGINS = {"official", "human", "llm_draft", "template", "community"}
VALID_STATUSES = {"reviewed", "provisional"}
VALID_SOURCE_TIERS = {
    "official",
    "bank_published",
    "bank_or_gov_hosted",
    "third_party",
}
VALID_SOURCE_FIELDS = {"tactics", "signals", "never_does", "advice", "report_to"}
VALID_SOURCE_QUALITIES = {"low", "medium", "high"}


def test_typology_schema_and_legacy_warnings():
    files = sorted(TYPOLOGY_DIR.glob("*.yaml"))
    assert files, f"No typology YAML files found under {TYPOLOGY_DIR}"

    typologies = [yaml.safe_load(path.read_text(encoding="utf-8")) for path in files]
    ids = [typology["id"] for typology in typologies]
    assert len(ids) == len(set(ids)), "Typology ids must be unique"

    legacy_warnings = []
    for typology in typologies:
        assert REQUIRED_FIELDS <= typology.keys()
        assert typology["category"] in VALID_CATEGORIES
        assert isinstance(typology["legacy"], bool)
        if "examples_pending" in typology:
            assert isinstance(typology["examples_pending"], bool)
            assert not typology["legacy"]
        if "source_quality" in typology:
            assert typology["source_quality"] in VALID_SOURCE_QUALITIES
        for field in ("tactics", "signals", "never_does", "advice", "report_to", "sources", "examples"):
            assert isinstance(typology[field], list), f"{typology['id']}: {field} must be a list"
        if "unsourced_notes" in typology:
            assert isinstance(typology["unsourced_notes"], list)
            assert all(
                isinstance(note, str) and note.strip()
                for note in typology["unsourced_notes"]
            )

        for example in typology["examples"]:
            assert {"text", "language", "channel", "origin", "status"} <= example.keys()
            assert example["language"] in VALID_LANGUAGES
            assert example["channel"] in VALID_CHANNELS
            assert example["origin"] in VALID_ORIGINS
            assert example["status"] in VALID_STATUSES
        for source in typology["sources"]:
            assert {"file", "page", "source_tier"} <= source.keys()
            assert source["source_tier"] in VALID_SOURCE_TIERS
            if "fields" in source:
                assert source["fields"]
                assert set(source["fields"]) <= VALID_SOURCE_FIELDS
            assert (BACKEND_DIR / "kb" / "sources" / source["file"]).is_file()
            assert isinstance(source["page"], int) and source["page"] > 0
        if typology["legacy"]:
            missing = []
            if not typology["sources"]:
                missing.append("sources")
            if not any(example["language"] == "te" for example in typology["examples"]):
                missing.append("Telugu examples")
            if missing:
                legacy_warnings.append(f"{typology['id']}: missing {', '.join(missing)}")
        else:
            assert typology["sources"], f"{typology['id']}: at least one source is required"
            examples_pending = typology.get("examples_pending", False)
            if examples_pending:
                assert typology["examples"] == []
            else:
                languages = {example["language"] for example in typology["examples"]}
                assert VALID_LANGUAGES <= languages, f"{typology['id']}: both en and te examples are required"

    print("Legacy typology warnings:")
    for warning in legacy_warnings:
        print(f"  {warning}")
    assert all(typology["legacy"] for typology in typologies if typology["sources"] == [])


def test_non_legacy_typology_can_defer_examples_with_source_tier():
    typology = {
        "id": "pending-example-test",
        "name": "Pending Example Test",
        "category": "scam",
        "tactics": [],
        "signals": [],
        "never_does": [],
        "advice": [],
        "report_to": [],
        "last_reviewed": None,
        "sources": [
            {
                "file": "ncert_ciet_cyber_awareness_2024.pdf",
                "page": 17,
                "source_tier": "official",
            }
        ],
        "examples": [],
        "legacy": False,
        "examples_pending": True,
    }

    validate_typologies([typology])

    typology["sources"][0]["source_tier"] = "unverified"
    with pytest.raises(ValueError, match="invalid source_tier"):
        validate_typologies([typology])


def test_documented_source_tiers_are_accepted_by_schema():
    assert VALID_SOURCE_TIERS == {
        "official",
        "bank_published",
        "bank_or_gov_hosted",
        "third_party",
    }

    for source_tier in VALID_SOURCE_TIERS:
        typology = {
            "id": f"source-tier-{source_tier}",
            "name": "Source Tier Test",
            "category": "scam",
            "tactics": [],
            "signals": [],
            "never_does": [],
            "advice": [],
            "report_to": [],
            "last_reviewed": None,
            "sources": [
                {
                    "file": "unionbank_senior_citizen_guide_v5.pdf",
                    "page": 1,
                    "source_tier": source_tier,
                }
            ],
            "examples": [],
            "legacy": True,
        }
        validate_typologies([typology])


def test_ncert_reporting_page_is_scoped_to_report_to():
    typologies = [
        yaml.safe_load(path.read_text(encoding="utf-8"))
        for path in TYPOLOGY_DIR.glob("*.yaml")
    ]

    report_page_citations = [
        source
        for typology in typologies
        for source in typology["sources"]
        if source["file"] == "ncert_ciet_cyber_awareness_2024.pdf"
        and source["page"] == 32
    ]
    assert report_page_citations
    assert all(
        source.get("fields") == ["report_to"] for source in report_page_citations
    )


def test_ncert_reporting_page_cannot_support_tactics():
    typology = {
        "id": "invalid-source-field-test",
        "name": "Invalid Source Field Test",
        "category": "scam",
        "tactics": [],
        "signals": [],
        "never_does": [],
        "advice": [],
        "report_to": [],
        "last_reviewed": None,
        "sources": [
            {
                "file": "ncert_ciet_cyber_awareness_2024.pdf",
                "page": 32,
                "source_tier": "official",
                "fields": ["tactics"],
            }
        ],
        "examples": [],
        "legacy": True,
    }

    with pytest.raises(ValueError, match="NCERT page 32 may only support report_to"):
        validate_typologies([typology])


def test_unmatched_legacy_patterns_remain_unsourced():
    legacy_unsourced_ids = {
        "remote-access-app-scam",
        "electricity-disconnection-scam",
        "grandchild-voice-clone-scam",
        "fake-delivery-fee",
        "fake-customer-care",
        "relative-distress",
    }
    typologies = {
        yaml.safe_load(path.read_text(encoding="utf-8"))["id"]: yaml.safe_load(
            path.read_text(encoding="utf-8")
        )
        for path in TYPOLOGY_DIR.glob("*.yaml")
    }

    assert legacy_unsourced_ids <= typologies.keys()
    for typology_id in legacy_unsourced_ids:
        assert typologies[typology_id]["legacy"] is True
        assert typologies[typology_id]["sources"] == []
    assert any(
        "safe account" in note.lower()
        for note in typologies["fake-bank-official-call"]["unsourced_notes"]
    )


def test_legacy_fee_example_details_are_marked_unsourced():
    typologies = {
        yaml.safe_load(path.read_text(encoding="utf-8"))["id"]: yaml.safe_load(
            path.read_text(encoding="utf-8")
        )
        for path in TYPOLOGY_DIR.glob("*.yaml")
    }

    job_notes = " ".join(typologies["job-advance-fee"]["unsourced_notes"]).lower()
    lottery_notes = " ".join(typologies["lottery-prize-fee"]["unsourced_notes"]).lower()

    assert all(
        term in job_notes
        for term in ("60,000", "5,000", "bank-account", "24-hour")
    )
    assert all(
        term in lottery_notes
        for term in ("25-lakh", "processing fee", "taxes", "deadline")
    )


def test_provisional_legitimate_example_cannot_support_safe_verdict():
    provisional = RetrievedPattern(
        id="provisional-legitimate",
        category="safe",
        text="PROVISIONAL PRIVATE EXAMPLE",
        score=0.9,
        status="provisional",
    )
    result = {
        "verdict": "safe",
        "confidence": 80,
        "reasoning": "Model output.",
        "red_flags": [],
        "advice": _ADVICE_EN["safe"],
    }

    guarded = _apply_safety_floor(
        "Hello, see you tomorrow.",
        result,
        [provisional],
        no_confident_match=False,
    )

    assert guarded["verdict"] != "safe"
    assert "PROVISIONAL PRIVATE EXAMPLE" not in guarded["reasoning"]
    assert _mock_score("Hello, see you tomorrow.", [provisional])[3] != "safe"
    assert "PROVISIONAL PRIVATE EXAMPLE" not in str(
        _mock_verdict("Hello, see you tomorrow.", [provisional])
    )


def test_retrieval_preserves_provisional_status():
    retrieved = SimpleRetriever(
        [
            {
                "id": "provisional-scam",
                "category": "scam",
                "text": "Claim your urgent refund today.",
                "status": "provisional",
            }
        ]
    ).retrieve("Claim your urgent refund today.")

    assert retrieved
    assert retrieved[0].status == "provisional"


def test_provisional_examples_are_not_sent_as_quotable_llm_evidence(monkeypatch):
    provisional_text = "PROVISIONAL PRIVATE EXAMPLE"
    captured_prompt = {}

    class FakeGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self.create)
            )

        def create(self, **kwargs):
            captured_prompt["system"] = kwargs["messages"][0]["content"]
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=json.dumps(
                                {
                                    "verdict": "suspicious",
                                    "confidence": 50,
                                    "reasoning": "Check through an official channel.",
                                    "red_flags": ["Unverified claim."],
                                    "advice": ["Verify before taking action."],
                                }
                            )
                        )
                    )
                ]
            )

    monkeypatch.setitem(sys.modules, "groq", SimpleNamespace(Groq=FakeGroq))
    from app.llm import _groq_verdict

    _groq_verdict(
        "An unrelated message.",
        [
            RetrievedPattern(
                id="provisional-scam",
                category="scam",
                text=provisional_text,
                score=0.8,
                status="provisional",
            )
        ],
    )

    assert provisional_text not in captured_prompt["system"]
