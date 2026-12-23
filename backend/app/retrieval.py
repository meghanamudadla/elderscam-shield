"""TF-IDF retrieval over the curated knowledge base and optional local SMS data.

Kept deliberately dependency-light: scikit-learn only, no model downloads.
For a real deployment this would be a vector DB (see README), but TF-IDF is
surprisingly effective for short pattern matching and runs offline. Dataset
matches expose only weak labels and similarity scores, never the SMS text.
"""

import json
import logging
import os
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .knowledge_base import KNOWLEDGE_BASE

logger = logging.getLogger(__name__)

_VALID_FRAUD_TYPES = {
    "OTP Phishing",
    "UPI Request Scam",
    "Generic Promo Fraud",
    "Lottery/Prize Scam",
    "KYC Scam",
    "Investment Scam",
    "Loan Scam",
    "Insurance Scam",
    "Fake Police/Court Notice",
    "Job Scam",
}


@dataclass(frozen=True)
class RetrievedPattern:
    id: str
    category: str
    text: str
    score: float
    status: str = "reviewed"
    origin: str = "human"


@dataclass(frozen=True)
class RetrievedSmsMatch:
    label: str
    fraud_type: str | None
    score: float


class SimpleRetriever:
    def __init__(self, patterns: list[dict] | None = None) -> None:
        self.patterns = list(patterns or KNOWLEDGE_BASE)
        texts = [p["text"] for p in self.patterns]
        self._vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            lowercase=True,
        )
        # fit_transform on the knowledge base; query vectors are transformed
        # against the same vocabulary at retrieval time.
        self._pattern_matrix = self._vectorizer.fit_transform(texts)

    def retrieve(self, query: str, k: int = 4) -> list[RetrievedPattern]:
        """Rank knowledge-base patterns against the query, descending by score.

        Returns no patterns when every score is zero. An unrelated message
        must not inherit the verdict of an arbitrary knowledge-base entry.
        """
        query_vec = self._vectorizer.transform([query or ""])
        scores = cosine_similarity(query_vec, self._pattern_matrix).flatten()
        if not len(scores) or max(scores) <= 0:
            return []
        ranked = sorted(
            (
                RetrievedPattern(
                    id=p["id"],
                    category=p["category"],
                    text=p["text"],
                    score=float(score),
                    status=p.get("status", "reviewed"),
                    origin=p.get("origin", "human"),
                )
                for p, score in zip(self.patterns, scores)
            ),
            key=lambda r: r.score,
            reverse=True,
        )
        return ranked[: max(1, min(k, len(ranked)))]


class LabeledSmsRetriever:
    """Retrieve weak label hints from explicitly labeled local SMS examples."""

    MIN_SIMILARITY = 0.30
    MAX_MESSAGE_LENGTH = 5000

    def __init__(self, path: str | Path) -> None:
        examples: dict[str, tuple[str, str, str | None]] = {}
        conflicting_messages: set[str] = set()
        skipped = 0

        with Path(path).expanduser().open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Invalid JSON in SMS dataset at line {line_number}"
                    ) from exc
                if not isinstance(row, dict):
                    raise ValueError(
                        f"SMS dataset row {line_number} must be a JSON object"
                    )

                message = row.get("message")
                label = row.get("label")
                if (
                    not isinstance(message, str)
                    or not message.strip()
                    or len(message) > self.MAX_MESSAGE_LENGTH
                    or not isinstance(label, str)
                    or label not in {"fraud", "legit"}
                ):
                    skipped += 1
                    continue

                message = message.strip()
                normalized = " ".join(
                    unicodedata.normalize("NFKC", message).casefold().split()
                )
                if normalized in conflicting_messages:
                    skipped += 1
                    continue

                fraud_type = row.get("fraud_type")
                if not isinstance(fraud_type, str) or fraud_type not in _VALID_FRAUD_TYPES:
                    fraud_type = None

                previous = examples.get(normalized)
                if previous is not None:
                    if previous[1] != label:
                        examples.pop(normalized)
                        conflicting_messages.add(normalized)
                    skipped += 1
                    continue
                examples[normalized] = (message, label, fraud_type)

        if not examples:
            raise ValueError("SMS dataset contains no usable labeled messages")

        self._messages = [item[0] for item in examples.values()]
        self._labels = [item[1] for item in examples.values()]
        self._fraud_types = [item[2] for item in examples.values()]
        self._vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            lowercase=True,
        )
        self._matrix = self._vectorizer.fit_transform(self._messages)
        logger.info(
            "Loaded %d labeled SMS examples; skipped %d unusable or duplicate rows.",
            len(self._messages),
            skipped,
        )

    def retrieve(self, query: str, k: int = 3) -> list[RetrievedSmsMatch]:
        if not query.strip() or k <= 0:
            return []

        query_vector = self._vectorizer.transform([query])
        scores = cosine_similarity(query_vector, self._matrix).flatten()
        ranked_indices = scores.argsort()[::-1]
        matches = []
        for index in ranked_indices:
            score = float(scores[index])
            if score < self.MIN_SIMILARITY:
                break
            matches.append(
                RetrievedSmsMatch(
                    label=self._labels[index],
                    fraud_type=self._fraud_types[index],
                    score=score,
                )
            )
            if len(matches) >= k:
                break
        return matches


@lru_cache(maxsize=4)
def _load_labeled_sms_retriever(path: str) -> LabeledSmsRetriever:
    return LabeledSmsRetriever(path)


def get_labeled_sms_retriever() -> LabeledSmsRetriever | None:
    """Load the optional local SMS dataset when its path is configured."""
    path = os.environ.get("SMS_FRAUD_DATASET_PATH", "").strip()
    if not path:
        return None
    return _load_labeled_sms_retriever(path)


_retriever: SimpleRetriever | None = None


def get_retriever() -> SimpleRetriever:
    """Module-level singleton so the vectorizer is fit only once per process."""
    global _retriever
    if _retriever is None:
        _retriever = SimpleRetriever()
    return _retriever