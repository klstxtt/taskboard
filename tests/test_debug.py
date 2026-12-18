"""Tests for the debug router after the session 4 triage (docs/scan-triage.md)."""
import hashlib


def test_etag_is_the_md5_of_the_text(anonymous_client):
    response = anonymous_client.get("/debug/etag", params={"text": "hello"})
    assert response.status_code == 200
    assert response.json() == {"etag": hashlib.md5(b"hello").hexdigest()}


def test_dangerous_debug_endpoints_are_gone(anonymous_client):
    # F1, F2 and F4 were eliminated: these routes must not exist any more.
    for path in ("/debug/ping", "/debug/calc", "/debug/admin"):
        assert anonymous_client.get(path).status_code == 404
