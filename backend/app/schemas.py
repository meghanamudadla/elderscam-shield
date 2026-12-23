"""Pydantic request/response models shared by the API."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .knowledge_base import KNOWLEDGE_BASE

_PATTERN_IDS = {pattern["id"] for pattern in KNOWLEDGE_BASE}


class AnalyzeRequest(BaseModel):
    message: str = Field(
        ..., max_length=5000, description="The suspicious message to analyze"
    )
    language: Literal["en", "te"] = Field(
        "en", description='Reply language: "en" or "te"'
    )


class LinkCheckResponse(BaseModel):
    host: str
    status: Literal["Verified official", "Known malicious", "Unverified"]
    reputation_status: str
    domain_match: bool


class VerdictResponse(BaseModel):
    verdict: str = Field(..., description='One of "scam", "suspicious", "safe"')
    confidence: int = Field(..., ge=0, le=100, description="Confidence 0-100")
    reasoning: str = Field(..., description="Human-readable explanation")
    red_flags: list[str] = Field(default_factory=list)
    advice: list[str] = Field(default_factory=list)
    matched_patterns: list[str] = Field(
        default_factory=list, description="IDs of knowledge-base patterns matched"
    )
    source: Literal["ai", "offline_rules"] | None = None
    link_checks: list[LinkCheckResponse] = Field(default_factory=list)


class ReportIn(BaseModel):
    snippet: str = Field(..., max_length=200, description="Short snippet of the message")
    verdict: Literal["scam", "suspicious", "safe"] = Field(
        ..., description="Verdict given for this message"
    )
    category: str = Field(
        "other", description="Top matched knowledge-base pattern id (or 'other')"
    )

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value != "other" and value not in _PATTERN_IDS:
            raise ValueError("category must be a known pattern id or 'other'")
        return value


class ReportOut(BaseModel):
    snippet: str
    verdict: str
    reported_at: str