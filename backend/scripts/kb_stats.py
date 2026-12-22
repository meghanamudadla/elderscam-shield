"""Print counts for the YAML knowledge base."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Any


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.kb_data import load_typologies  # noqa: E402
from app.signal_matching import load_signal_catalog  # noqa: E402


LANGUAGES = ("en", "te")
CHANNELS = ("sms", "whatsapp", "call_transcript", "email")
TRUST_TIERS = ("reviewed", "provisional")


def print_stats(typologies: list[dict[str, Any]]) -> None:
    category_counts = Counter(typology["category"] for typology in typologies)
    pending_typologies = [
        typology for typology in typologies if typology.get("examples_pending", False)
    ]
    language_counts: Counter[str] = Counter()
    channel_counts: Counter[str] = Counter()
    trust_counts: Counter[str] = Counter()

    for typology in typologies:
        for example in typology["examples"]:
            language_counts[example["language"]] += 1
            channel_counts[example["channel"]] += 1
            trust_counts[example["status"]] += 1

    print("Typologies:")
    print(f"  scam: {category_counts['scam']}")
    print(f"  legitimate: {category_counts['legitimate']}")
    print(f"  total: {len(typologies)}")
    print("Typologies with examples pending:")
    print(f"  total: {len(pending_typologies)}")
    for typology in pending_typologies:
        print(f"  {typology['id']} ({typology['category']})")

    print("Examples per typology:")
    for typology in typologies:
        print(
            f"  {typology['id']} ({typology['category']}): "
            f"{len(typology['examples'])}"
        )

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

    signals = load_signal_catalog()
    signal_status_counts = Counter(signal["status"] for signal in signals)
    signal_weight_counts = Counter(signal["weight"] for signal in signals)
    signal_phrase_counts = Counter(
        language
        for signal in signals
        for language, phrases in signal["phrases"].items()
        for _ in phrases
    )
    print("Signals:")
    print(f"  total: {len(signals)}")
    for status in ("reviewed", "provisional"):
        print(f"  {status}: {signal_status_counts[status]}")
    print("Signal phrases per language:")
    for language in LANGUAGES:
        print(f"  {language}: {signal_phrase_counts[language]}")
    print("Signals per weight:")
    for weight in ("low", "medium", "high"):
        print(f"  {weight}: {signal_weight_counts[weight]}")


if __name__ == "__main__":
    print_stats(load_typologies())
