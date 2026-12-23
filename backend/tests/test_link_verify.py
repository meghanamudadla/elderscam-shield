from app import link_verify


def _mock_response(payload):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return payload

    return Response()


def test_exact_urlhaus_match_is_known_malicious(monkeypatch):
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return _mock_response(
            {"query_status": "ok", "threat": "malware_download"}
        )

    monkeypatch.setattr(link_verify.requests, "post", fake_post)
    monkeypatch.setenv("URLHAUS_AUTH_KEY", "test-auth")
    monkeypatch.setenv("SCAMSHIELD_OFFICIAL_DOMAINS", "")

    result = link_verify.check_message_links(
        "Visit https://bad.example/payload.bin."
    )

    assert result == [
        {
            "host": "bad.example",
            "status": "Known malicious",
            "reputation_status": "listed_malware_distribution",
            "domain_match": False,
        }
    ]
    assert calls[0][0] == link_verify.URLHAUS_LOOKUP_URL
    assert calls[0][1]["data"] == {"url": "https://bad.example/payload.bin"}
    assert calls[0][1]["allow_redirects"] is False
    assert calls[0][1]["headers"] == {"Auth-Key": "test-auth"}


def test_lookalike_host_is_not_verified_by_substring(monkeypatch):
    monkeypatch.setattr(
        link_verify.requests,
        "post",
        lambda *args, **kwargs: _mock_response({"query_status": "no_results"}),
    )
    monkeypatch.setenv("URLHAUS_AUTH_KEY", "test-auth")
    monkeypatch.setenv("SCAMSHIELD_OFFICIAL_DOMAINS", "shop.example")

    result = link_verify.check_message_links(
        "Track at https://shop.example.attacker.test/orders/42"
    )

    assert result[0]["host"] == "shop.example.attacker.test"
    assert result[0]["domain_match"] is False
    assert result[0]["status"] == "Unverified"


def test_exact_official_host_requires_successful_reputation_lookup(monkeypatch):
    monkeypatch.setattr(
        link_verify.requests,
        "post",
        lambda *args, **kwargs: _mock_response({"query_status": "no_results"}),
    )
    monkeypatch.setenv("URLHAUS_AUTH_KEY", "test-auth")
    monkeypatch.setenv("SCAMSHIELD_OFFICIAL_DOMAINS", "SHOP.EXAMPLE.")

    result = link_verify.check_message_links("https://shop.example/orders/42")

    assert result[0]["domain_match"] is True
    assert result[0]["status"] == "Verified official"


def test_token_bearing_urls_are_not_sent_to_urlhaus(monkeypatch):
    calls = []
    monkeypatch.setattr(
        link_verify.requests,
        "post",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )
    monkeypatch.setenv("URLHAUS_AUTH_KEY", "test-auth")
    monkeypatch.setenv("SCAMSHIELD_OFFICIAL_DOMAINS", "")

    results = link_verify.check_message_links(
        "https://store.example/verify?token=secret123 "
        "https://store.example/verify/abc123 "
        "https://store.example/track/0123456789abcdef0123456789abcdef"
    )

    assert len(results) == 3
    assert all(result["status"] == "Unverified" for result in results)
    assert all(result["reputation_status"] == "skipped_sensitive_url" for result in results)
    assert calls == []


def test_unconfigured_urlhaus_leaves_unknown_link_unverified(monkeypatch):
    monkeypatch.delenv("URLHAUS_AUTH_KEY", raising=False)
    monkeypatch.setenv("SCAMSHIELD_OFFICIAL_DOMAINS", "")

    result = link_verify.check_message_links("www.store.example/orders/42")

    assert result[0]["status"] == "Unverified"
    assert result[0]["reputation_status"] == "provider_not_configured"
