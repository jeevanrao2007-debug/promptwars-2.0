"""Extended tests for firebase_service — error/fallback paths."""

import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from services import firebase_service  # noqa: E402
from services.firestore_adapter import FirestoreAdapter  # noqa: E402


# ---------------------------------------------------------------------------
# Basic constant checks (existing)
# ---------------------------------------------------------------------------
def test_firebase_constants_defined():
    assert firebase_service.SESSIONS_COLLECTION == "sessions"
    assert firebase_service.INTERACTIONS_COLLECTION == "interactions"


def test_get_firestore_client_handles_missing_sdk(monkeypatch):
    monkeypatch.setattr(firebase_service, "firebase_admin", None)
    # Reset cached client so it re-initialises
    monkeypatch.setattr(firebase_service, "_db_client", None)
    monkeypatch.setattr(firebase_service, "_init_error", None)
    client = firebase_service._get_firestore_client()
    assert client is None


def test_create_session_returns_none_when_no_db(monkeypatch):
    monkeypatch.setattr(firebase_service, "_get_firestore_client", lambda: None)
    sid = firebase_service.create_session({"user_profile": {}})
    assert sid is None


# ---------------------------------------------------------------------------
# FirestoreAdapter unit tests (no real Firebase needed)
# ---------------------------------------------------------------------------
def test_adapter_create_session_none_db():
    adapter = FirestoreAdapter(None)
    result = adapter.create_session({"user_profile": {}})
    assert result is None


def test_adapter_log_interaction_none_db():
    adapter = FirestoreAdapter(None)
    result = adapter.log_interaction("sess-1", {"message": "hi"})
    assert result is None


def test_adapter_log_interaction_empty_session_id():
    adapter = FirestoreAdapter(None)
    result = adapter.log_interaction("", {"message": "hi"})
    assert result is None


def test_adapter_get_session_summary_none_db():
    adapter = FirestoreAdapter(None)
    summary = adapter.get_session_summary("sess-abc")
    assert summary["source"] == "unavailable"
    assert summary["interactions"] == []


def test_adapter_get_session_summary_empty_id():
    adapter = FirestoreAdapter(None)
    summary = adapter.get_session_summary("")
    assert summary["source"] == "invalid"


def test_normalize_user_profile_handles_missing_fields():
    adapter = FirestoreAdapter(None)
    result = adapter._normalize_user_profile({})
    assert result["registered"] is False
    assert result["verified"] is False
    assert result["state"] == ""


def test_normalize_interaction_sets_timestamp():
    from datetime import datetime
    adapter = FirestoreAdapter(None)
    result = adapter._normalize_interaction({"message": "hi", "response": "hello", "stage": "registration"})
    assert result["message"] == "hi"
    assert result["response"] == "hello"
    assert isinstance(result["timestamp"], datetime)


def test_get_session_summary_invalid_session_id():
    summary = firebase_service.get_session_summary("")
    assert summary["source"] == "invalid"
    assert summary["note"] == "Session ID is required."
