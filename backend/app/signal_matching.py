"""Load and match short, language-specific detection signals."""

from __future__ import annotations

import copy
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


BACKEND_DIR = Path(__file__).resolve().parents[1]
SIGNALS_PATH = BACKEND_DIR / "kb" / "signals" / "signals.yaml"
VALID_LANGUAGES = {"en", "te"}
VALID_WEIGHTS = {"low", "medium", "high"}
VALID_STATUSES = {"provisional", "reviewed"}
ZERO_WIDTH_CHARACTERS = {"\u200b", "\u200c", "\u200d", "\ufeff"}


def _read_signal_catalog(path: Path) -> list[dict[str, Any]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("signals"), list):
        raise ValueError(f"{path}: expected a mapping with a signals list")

    signals = data["signals"]
    seen_ids: set[str] = set()
    for signal in signals:
        if not isinstance(signal, dict):
            raise ValueError(f"{path}: each signal must be a mapping")
        required = {"id", "name", "description", "phrases", "weight", "status"}
        missing = required - signal.keys()
        if missing:
            raise ValueError(f"{path}: signal missing fields: {', '.join(sorted(missing))}")
        signal_id = signal["id"]
        if not isinstance(signal_id, str) or not signal_id or signal_id in seen_ids:
            raise ValueError(f"{path}: signal ids must be unique non-empty strings")
        seen_ids.add(signal_id)
        if signal["weight"] not in VALID_WEIGHTS:
            raise ValueError(f"{signal_id}: invalid weight {signal['weight']!r}")
        if signal["status"] not in VALID_STATUSES:
            raise ValueError(f"{signal_id}: invalid status {signal['status']!r}")
        phrases = signal["phrases"]
        if not isinstance(phrases, dict) or set(phrases) != VALID_LANGUAGES:
            raise ValueError(f"{signal_id}: phrases must define en and te")
        for language, language_phrases in phrases.items():
            if not isinstance(language_phrases, list) or not language_phrases:
                raise ValueError(f"{signal_id}: {language} phrases must be a non-empty list")
            for phrase in language_phrases:
                if not isinstance(phrase, str) or not 2 <= len(phrase.split()) <= 8:
                    raise ValueError(f"{signal_id}: each phrase must contain 2 to 8 words")
                if language == "te" and not any(
                    "\u0c00" <= char <= "\u0c7f" for char in phrase
                ):
                    raise ValueError(f"{signal_id}: Telugu phrase must use Telugu script")
    return signals


@lru_cache(maxsize=1)
def _load_default_catalog() -> list[dict[str, Any]]:
    return _read_signal_catalog(SIGNALS_PATH)


def load_signal_catalog(path: Path | None = None) -> list[dict[str, Any]]:
    """Load the catalog, returning an independent copy for callers."""
    catalog = _load_default_catalog() if path is None else _read_signal_catalog(Path(path))
    return copy.deepcopy(catalog)


def _tokens(text: str) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    for char in text:
        category = unicodedata.category(char)
        if char.isalnum() or char == "_" or category.startswith("M"):
            current.append(char)
        elif current:
            tokens.append("".join(current))
            current.clear()
    if current:
        tokens.append("".join(current))
    return tokens


def _token_variants(text: str) -> list[list[str]]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    variants = {
        "".join(char for char in normalized if char not in ZERO_WIDTH_CHARACTERS),
        "".join(
            " " if char in ZERO_WIDTH_CHARACTERS else char for char in normalized
        ),
    }
    return [_tokens(variant) for variant in variants]


def _contains_token_sequence(message_tokens: list[str], phrase_tokens: list[str]) -> bool:
    if not phrase_tokens or len(phrase_tokens) > len(message_tokens):
        return False
    width = len(phrase_tokens)
    return any(
        message_tokens[index : index + width] == phrase_tokens
        for index in range(len(message_tokens) - width + 1)
    )


def match_signals(
    message: str,
    language: str,
    signals: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Return each matching signal once using exact contiguous token matching."""
    if language not in VALID_LANGUAGES:
        raise ValueError(f"Unsupported signal language: {language!r}")

    catalog = signals if signals is not None else load_signal_catalog()
    message_variants = _token_variants(message)
    matched: list[dict[str, str]] = []
    for signal in catalog:
        for phrase in signal["phrases"][language]:
            phrase_tokens = _tokens(unicodedata.normalize("NFKC", phrase).casefold())
            if any(
                _contains_token_sequence(tokens, phrase_tokens)
                for tokens in message_variants
            ):
                matched.append(
                    {
                        "id": signal["id"],
                        "weight": signal["weight"],
                        "status": signal["status"],
                        "phrase": phrase,
                    }
                )
                break
    return matched
