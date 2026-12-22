"""Print baseline counts for the current static knowledge base."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Any


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.knowledge_base import KNOWLEDGE_BASE  # noqa: E402


LANGUAGES = ("en", "te")
CHANNELS = ("sms", "whatsapp", "call_transcript", "email")
TRUST_TIERS = ("reviewed", "provisional")


def _category(entry: dict[str, Any]) -> str:
    category = entry.get("category", "unknown")
    return "legitimate" if category == "safe" else category


def _examples(entry: dict[str, Any]) -> list[dict[str, Any]]:
    examples = entry.get("examples")
    if isinstance(examples, list):
        return [example for example in examples if isinstance(example, dict)]

    # The legacy knowledge base stores one English representative text per entry.
    return [
        {
            "text": entry.get("text", ""),
            "language": entry.get("language", "en"),
            "channel": entry.get("channel", "unspecified"),
            "status": entry.get("status", "unspecified"),
        }
    ]


def print_stats(entries: list[dict[str, Any]]) -> None:
    category_counts = Counter(_category(entry) for entry in entries)
    language_counts: Counter[str] = Counter()
    channel_counts: Counter[str] = Counter()
    trust_counts: Counter[str] = Counter()
    example_counts: list[tuple[str, str, int]] = []

    for entry in entries:
        examples = _examples(entry)
        entry_id = str(entry.get("id", "unknown"))
        example_counts.append((entry_id, _category(entry), len(examples)))

        for example in examples:
            language_counts[str(example.get("language", "unspecified"))] += 1
            channel_counts[str(example.get("channel", "unspecified"))] += 1
            trust = example.get("status", example.get("trust_tier", "unspecified"))
            trust_counts[str(trust)] += 1

    print("Typologies:")
    print(f"  scam: {category_counts['scam']}")
    print(f"  legitimate: {category_counts['legitimate']}")
    print(f"  total: {len(entries)}")

    print("Examples per typology:")
    for entry_id, category, count in example_counts:
        print(f"  {entry_id} ({category}): {count}")

    print("Examples per language:")
    for language in LANGUAGES:
        print(f"  {language}: {language_counts[language]}")
    for language, count in sorted(language_counts.items()):
        if language not in LANGUAGES:
            print(f"  {language}: {count}")

    print("Examples per channel:")
    for channel in CHANNELS:
        print(f"  {channel}: {channel_counts[channel]}")
    for channel, count in sorted(channel_counts.items()):
        if channel not in CHANNELS:
            print(f"  {channel}: {count}")

    print("Examples per trust tier:")
    for trust_tier in TRUST_TIERS:
        print(f"  {trust_tier}: {trust_counts[trust_tier]}")
    for trust_tier, count in sorted(trust_counts.items()):
        if trust_tier not in TRUST_TIERS:
            print(f"  {trust_tier}: {count}")


if __name__ == "__main__":
    print_stats(KNOWLEDGE_BASE)
