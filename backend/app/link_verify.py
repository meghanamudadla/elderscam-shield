"""Reputation lookups for message URLs without opening the destination."""

import logging
import os
import re
from urllib.parse import urlsplit

import requests

from .config import feature_enabled

logger = logging.getLogger(__name__)

URLHAUS_LOOKUP_URL = "https://urlhaus-api.abuse.ch/v1/url/"
URL_PATTERN = re.compile(
    r"(?:https?://|www\.)[^\s<>\"']+|"
    r"(?<![@\w])(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/[^\s<>\"']*)?",
    re.IGNORECASE,
)
SENSITIVE_PATH_SEGMENT = re.compile(r"^[A-Za-z0-9_-]{24,}$")
SENSITIVE_PATH_MARKER = re.compile(
    r"^(?:token|auth|verify|verification|confirm|confirmation|reset|recover|"
    r"magic|session|login|otp|code)$",
    re.IGNORECASE,
)
MAX_LINKS_PER_MESSAGE = 3
LOOKUP_TIMEOUT_SECONDS = 4


def _normalize_host(host: str) -> str:
    return host.rstrip(".").encode("idna").decode("ascii").lower()


def _parse_url(candidate: str) -> tuple[str, str] | None:
    value = candidate.rstrip(".,;:!?)]}>")
    if value.lower().startswith("www."):
        value = "https://" + value
    try:
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            return None
        if parsed.username is not None or parsed.password is not None:
            return None
        parsed.port
        host = _normalize_host(parsed.hostname)
    except (UnicodeError, ValueError):
        return None
    return value, host


def _contains_private_token(url: str) -> bool:
    parsed = urlsplit(url)
    if parsed.query or parsed.fragment:
        return True
    segments = [segment for segment in parsed.path.split("/") if segment]
    return any(
        SENSITIVE_PATH_SEGMENT.fullmatch(segment)
        or (
            SENSITIVE_PATH_MARKER.fullmatch(segment)
            and index + 1 < len(segments)
        )
        for index, segment in enumerate(segments)
    )


def _official_domains() -> set[str]:
    domains = set()
    for configured in os.environ.get("SCAMSHIELD_OFFICIAL_DOMAINS", "").split(","):
        domain = configured.strip()
        if not domain:
            continue
        try:
            domains.add(_normalize_host(domain))
        except UnicodeError:
            logger.warning("Ignoring invalid configured official domain.")
    return domains


def _result(
    host: str,
    status: str = "Unverified",
    reputation_status: str = "not_checked",
    domain_match: bool = False,
) -> dict:
    return {
        "host": host,
        "status": status,
        "reputation_status": reputation_status,
        "domain_match": domain_match,
    }


def check_url_reputation(url: str, host: str) -> dict:
    """Look up a non-tokenized URL with URLhaus; never request the URL itself."""
    domain_match = host in _official_domains()
    if _contains_private_token(url):
        return _result(
            host,
            reputation_status="skipped_sensitive_url",
            domain_match=domain_match,
        )
    if not feature_enabled("ENABLE_LINK_REPUTATION"):
        return _result(host, reputation_status="disabled", domain_match=domain_match)

    api_key = os.environ.get("URLHAUS_AUTH_KEY", "").strip()
    if not api_key:
        return _result(
            host,
            reputation_status="provider_not_configured",
            domain_match=domain_match,
        )

    try:
        response = requests.post(
            URLHAUS_LOOKUP_URL,
            headers={"Auth-Key": api_key},
            data={"url": url},
            timeout=LOOKUP_TIMEOUT_SECONDS,
            allow_redirects=False,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("URLhaus lookup failed (%s).", type(exc).__name__)
        return _result(
            host,
            reputation_status="lookup_unavailable",
            domain_match=domain_match,
        )

    if not isinstance(payload, dict):
        logger.warning("URLhaus returned an unexpected response shape.")
        return _result(
            host,
            reputation_status="invalid_provider_response",
            domain_match=domain_match,
        )

    query_status = payload.get("query_status")
    if query_status == "ok":
        urls = payload.get("urls")
        entries = urls if isinstance(urls, list) else [payload]
        if any(
            isinstance(entry, dict)
            and entry.get("threat") == "malware_download"
            for entry in entries
        ):
            return _result(
                host,
                status="Known malicious",
                reputation_status="listed_malware_distribution",
                domain_match=domain_match,
            )
    elif query_status != "no_results":
        logger.warning("URLhaus returned query status %r.", query_status)
        return _result(
            host,
            reputation_status="invalid_provider_response",
            domain_match=domain_match,
        )

    if domain_match:
        return _result(
            host,
            status="Verified official",
            reputation_status="no_urlhaus_match",
            domain_match=True,
        )
    return _result(
        host,
        reputation_status="no_urlhaus_match",
        domain_match=False,
    )


def check_message_links(message: str) -> list[dict]:
    """Check up to three distinct links, returning only host/status metadata."""
    checks = []
    seen_urls = set()
    for candidate in URL_PATTERN.findall(message):
        parsed = _parse_url(candidate)
        if parsed is None:
            continue
        url, host = parsed
        if url in seen_urls:
            continue
        seen_urls.add(url)
        checks.append(check_url_reputation(url, host))
        if len(checks) >= MAX_LINKS_PER_MESSAGE:
            break
    return checks
