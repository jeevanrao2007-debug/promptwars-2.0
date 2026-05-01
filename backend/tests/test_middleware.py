"""Tests for the SecurityHeadersMiddleware extracted to middleware.py."""

import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import main as app_main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from main import app  # noqa: E402

client = TestClient(app)

VALID_PROFILE = {
    "age": 25,
    "state": "Delhi",
    "registered": True,
    "verified": True,
}


def test_security_headers_present_on_evaluate(monkeypatch):
    monkeypatch.setattr(app_main, "create_session", lambda data: "s1")
    r = client.post("/api/evaluate", json=VALID_PROFILE)
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert r.headers.get("x-frame-options") == "DENY"
    assert r.headers.get("x-xss-protection") == "1; mode=block"


def test_strict_csp_on_api_routes(monkeypatch):
    monkeypatch.setattr(app_main, "create_session", lambda data: "s2")
    r = client.post("/api/evaluate", json=VALID_PROFILE)
    csp = r.headers.get("content-security-policy", "")
    assert "default-src 'self'" in csp


def test_hsts_header_present(monkeypatch):
    monkeypatch.setattr(app_main, "create_session", lambda data: "s3")
    r = client.post("/api/evaluate", json=VALID_PROFILE)
    hsts = r.headers.get("strict-transport-security", "")
    assert "max-age=63072000" in hsts
    assert "includeSubDomains" in hsts


def test_permissions_policy_present(monkeypatch):
    monkeypatch.setattr(app_main, "create_session", lambda data: "s4")
    r = client.post("/api/evaluate", json=VALID_PROFILE)
    policy = r.headers.get("permissions-policy", "")
    assert "camera=()" in policy


def test_health_cache_no_store():
    r = client.get("/health")
    assert "no-store" in r.headers.get("cache-control", "")


def test_relaxed_headers_for_docs():
    r = client.get("/docs")
    assert r.headers.get("x-frame-options") == "SAMEORIGIN"
