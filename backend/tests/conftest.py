"""Pytest fixtures shared across the entire test suite."""

import os
import sys

import pytest
from fastapi.testclient import TestClient

# Allow backend modules to be imported directly when running tests from
# the repository root.
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import main as app_main  # noqa: E402
from main import app  # noqa: E402


@pytest.fixture()
def client() -> TestClient:
    """Return a fresh TestClient for each test."""
    return TestClient(app, raise_server_exceptions=True)


@pytest.fixture()
def valid_profile() -> dict:
    """A user profile that evaluates to the ready_to_vote stage."""
    return {
        "age": 25,
        "state": "Delhi",
        "registered": True,
        "verified": True,
    }


@pytest.fixture()
def mock_session(monkeypatch) -> None:
    """Patch Firebase session creation to avoid real network calls."""
    monkeypatch.setattr(app_main, "create_session", lambda data: "test-session-id")
    monkeypatch.setattr(app_main, "log_interaction", lambda *a, **kw: None)


@pytest.fixture()
def mock_gemini(monkeypatch) -> None:
    """Patch Gemini response to avoid real API calls."""
    monkeypatch.setattr(
        app_main,
        "generate_response_bundle",
        lambda context: {
            "response": "You can register using Form 6.",
            "follow_up_questions": [
                "How do I register?",
                "What documents are required?",
            ],
        },
    )
