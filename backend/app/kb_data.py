"""Loading, validating, and flattening the YAML knowledge base."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import yaml

from .signal_matching import load_signal_catalog


BACKEND_DIR = Path(__file__).resolve().parents[1]
TYPOLOGY_DIR = BACKEND_DIR / "kb" / "typologies"
SOURCE_DIR = BACKEND_DIR / "kb" / "sources"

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
VALID_SOURCE_QUALITIES = {"low", "medium", "high"}
VALID_SOURCE_FIELDS = {
    "tactics",
    "signals",
    "never_does",
    "advice",
    "report_to",
}
REQUIRED_EXAMPLE_FIELDS = {"text", "language", "channel", "origin", "status"}


def validate_typologies(typologies: list[dict[str, Any]]) -> None:
    ids: set[str] = set()
    for typology in typologies:
        missing_fields = REQUIRED_FIELDS - typology.keys()
        if missing_fields:
            raise ValueError(
                f"Typology is missing required fields: {', '.join(sorted(missing_fields))}"
            )

        typology_id = typology["id"]
        if not isinstance(typology_id, str) or not typology_id:
            raise ValueError("Typology id must be a non-empty string")
        if typology_id in ids:
            raise ValueError(f"Duplicate typology id: {typology_id}")
        ids.add(typology_id)

        if typology["category"] not in VALID_CATEGORIES:
            raise ValueError(f"{typology_id}: invalid category {typology['category']!r}")
        if not isinstance(typology["legacy"], bool):
            raise ValueError(f"{typology_id}: legacy must be a boolean")
        examples_pending = typology.get("examples_pending", False)
        if not isinstance(examples_pending, bool):
            raise ValueError(f"{typology_id}: examples_pending must be a boolean")
        if examples_pending and typology["legacy"]:
            raise ValueError(f"{typology_id}: only non-legacy typologies can have pending examples")
        source_quality = typology.get("source_quality")
        if source_quality is not None and source_quality not in VALID_SOURCE_QUALITIES:
            raise ValueError(f"{typology_id}: invalid source_quality {source_quality!r}")
        if typology["last_reviewed"] is not None:
            try:
                date.fromisoformat(typology["last_reviewed"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{typology_id}: last_reviewed must be an ISO date or null") from exc

        for field in ("tactics", "signals", "never_does", "advice", "report_to", "sources", "examples"):
            if not isinstance(typology[field], list):
                raise ValueError(f"{typology_id}: {field} must be a list")
        if "unsourced_notes" in typology and (
            not isinstance(typology["unsourced_notes"], list)
            or any(
                not isinstance(note, str) or not note.strip()
                for note in typology["unsourced_notes"]
            )
        ):
            raise ValueError(f"{typology_id}: unsourced_notes must be a list of non-empty strings")

        for source in typology["sources"]:
            if not isinstance(source, dict) or not {"file", "page", "source_tier"} <= source.keys():
                raise ValueError(f"{typology_id}: each source needs a file, page, and source_tier")
            if (
                not isinstance(source["file"], str)
                or not source["file"]
                or not isinstance(source["page"], int)
                or source["page"] < 1
            ):
                raise ValueError(f"{typology_id}: invalid source file or page")
            if source["source_tier"] not in VALID_SOURCE_TIERS:
                raise ValueError(f"{typology_id}: invalid source_tier {source['source_tier']!r}")
            source_fields = source.get("fields")
            if source_fields is not None and (
                not isinstance(source_fields, list)
                or not source_fields
                or any(not isinstance(field, str) for field in source_fields)
                or not set(source_fields) <= VALID_SOURCE_FIELDS
            ):
                raise ValueError(f"{typology_id}: invalid source fields")
            if (
                source["file"] == "ncert_ciet_cyber_awareness_2024.pdf"
                and source["page"] == 32
                and source_fields != ["report_to"]
            ):
                raise ValueError(f"{typology_id}: NCERT page 32 may only support report_to")

        languages: set[str] = set()
        for example in typology["examples"]:
            if not isinstance(example, dict) or not REQUIRED_EXAMPLE_FIELDS <= example.keys():
                raise ValueError(f"{typology_id}: example is missing required fields")
            if not isinstance(example["text"], str) or not example["text"].strip():
                raise ValueError(f"{typology_id}: example text must be non-empty")
            if example["language"] not in VALID_LANGUAGES:
                raise ValueError(f"{typology_id}: invalid language {example['language']!r}")
            if example["channel"] not in VALID_CHANNELS:
                raise ValueError(f"{typology_id}: invalid channel {example['channel']!r}")
            if example["origin"] not in VALID_ORIGINS:
                raise ValueError(f"{typology_id}: invalid origin {example['origin']!r}")
            if example["status"] not in VALID_STATUSES:
                raise ValueError(f"{typology_id}: invalid status {example['status']!r}")
            languages.add(example["language"])

        if not typology["legacy"]:
            if not typology["sources"]:
                raise ValueError(f"{typology_id}: non-legacy typology needs a source")
            if examples_pending and typology["examples"]:
                raise ValueError(f"{typology_id}: pending examples must be empty")
            if not examples_pending and not VALID_LANGUAGES <= languages:
                raise ValueError(f"{typology_id}: non-legacy typology needs en and te examples")
            for source in typology["sources"]:
                if not (SOURCE_DIR / source["file"]).is_file():
                    raise ValueError(f"{typology_id}: source file not found: {source['file']}")


def load_typologies() -> list[dict[str, Any]]:
    typologies = []
    for path in sorted(TYPOLOGY_DIR.glob("*.yaml")):
        typology = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(typology, dict):
            raise ValueError(f"{path}: expected a YAML mapping")
        typologies.append(typology)
    if not typologies:
        raise ValueError(f"No typology YAML files found under {TYPOLOGY_DIR}")
    validate_typologies(typologies)
    validate_signal_links(typologies)
    return typologies


def validate_signal_links(typologies: list[dict[str, Any]]) -> None:
    signal_ids = {signal["id"] for signal in load_signal_catalog()}
    for typology in typologies:
        typology_id = typology["id"]
        required = typology.get("required")
        supporting = typology.get("supporting")
        if not isinstance(required, list) or not isinstance(supporting, list):
            raise ValueError(f"{typology_id}: required and supporting signal lists are required")
        if any(
            not isinstance(signal_id, str)
            for signal_id in required + supporting
        ):
            raise ValueError(f"{typology_id}: signal links must be strings")
        links = required + supporting
        if len(set(links)) < 2:
            raise ValueError(f"{typology_id}: at least two signal links are required")
        unknown = set(links) - signal_ids
        if unknown:
            raise ValueError(
                f"{typology_id}: unknown signal ids: {', '.join(sorted(unknown))}"
            )


def legacy_warnings(typologies: list[dict[str, Any]]) -> list[str]:
    warnings = []
    for typology in typologies:
        if not typology["legacy"]:
            continue
        missing = []
        if not typology["sources"]:
            missing.append("sources")
        if not any(example["language"] == "te" for example in typology["examples"]):
            missing.append("Telugu examples")
        if missing:
            warnings.append(f"{typology['id']}: missing {', '.join(missing)}")
    return warnings


def patterns_from_typologies(typologies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": typology["id"],
            "category": "safe" if typology["category"] == "legitimate" else "scam",
            "text": example["text"],
            "status": example["status"],
            "origin": example["origin"],
            "language": example["language"],
            "channel": example["channel"],
        }
        for typology in typologies
        for example in typology["examples"]
    ]
