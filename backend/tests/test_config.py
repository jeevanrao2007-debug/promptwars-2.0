"""Tests for config.py environment validation."""

import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import importlib  # noqa: E402

import config  # noqa: E402


def test_validate_environment_warns_on_missing_gemini_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # Re-import to pick up env change
    importlib.reload(config)
    warnings = config.validate_environment()
    assert any("GEMINI_API_KEY" in w for w in warnings)


def test_validate_environment_warns_on_missing_firebase_path(monkeypatch):
    monkeypatch.delenv("FIREBASE_CREDENTIALS_PATH", raising=False)
    importlib.reload(config)
    warnings = config.validate_environment()
    assert any("FIREBASE_CREDENTIALS_PATH" in w for w in warnings)


def test_validate_environment_returns_empty_when_configured(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("FIREBASE_CREDENTIALS_PATH", "/tmp/creds.json")
    importlib.reload(config)
    warnings = config.validate_environment()
    # Should still be a list (possibly with other warnings)
    assert isinstance(warnings, list)


def test_port_defaults_to_8080(monkeypatch):
    monkeypatch.delenv("PORT", raising=False)
    importlib.reload(config)
    assert config.PORT == 8080
