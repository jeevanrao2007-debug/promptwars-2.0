"""Tests for the main API endpoints."""

import main as app_main
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

VALID_PROFILE = {
    "age": 25,
    "state": "Delhi",
    "registered": True,
    "verified": True,
}


# ---------------------------------------------------------------------------
# /health
# ---------------------------------------------------------------------------
def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_sets_cache_no_store():
    """Health endpoint must never be cached."""
    response = client.get("/health")
    assert "no-store" in response.headers.get("cache-control", "")


# ---------------------------------------------------------------------------
# /api/evaluate
# ---------------------------------------------------------------------------
def test_evaluate_endpoint_returns_ready_to_vote(monkeypatch):
    monkeypatch.setattr(app_main, "create_session", lambda data: "test-session-id")

    response = client.post("/api/evaluate", json=VALID_PROFILE)
    assert response.status_code == 200

    data = response.json()
    assert data["stage"] == "ready_to_vote"
    assert data["readiness_score"] == 100
    assert data["session_id"] == "test-session-id"
    assert isinstance(data["links"], list)
    assert isinstance(data["checklist"], list)
    assert isinstance(data["next_steps"], list)


def test_evaluate_endpoint_rejects_invalid_age():
    response = client.post(
        "/api/evaluate",
        json={
            "age": 121,
            "state": "Delhi",
            "registered": False,
            "verified": False,
        },
    )
    assert response.status_code == 422


def test_evaluate_endpoint_rejects_negative_age():
    response = client.post(
        "/api/evaluate",
        json={"age": -1, "state": "Delhi", "registered": False, "verified": False},
    )
    assert response.status_code == 422


def test_evaluate_ineligible_stage(monkeypatch):
    monkeypatch.setattr(app_main, "create_session", lambda data: "sess-underage")
    response = client.post(
        "/api/evaluate",
        json={"age": 16, "state": "Mumbai", "registered": False, "verified": False},
    )
    assert response.status_code == 200
    assert response.json()["stage"] == "ineligible"
    assert response.json()["readiness_score"] == 0


def test_evaluate_registration_stage(monkeypatch):
    monkeypatch.setattr(app_main, "create_session", lambda data: "sess-reg")
    response = client.post(
        "/api/evaluate",
        json={"age": 22, "state": "Pune", "registered": False, "verified": False},
    )
    assert response.status_code == 200
    assert response.json()["stage"] == "registration"


def test_evaluate_verification_stage(monkeypatch):
    monkeypatch.setattr(app_main, "create_session", lambda data: "sess-ver")
    response = client.post(
        "/api/evaluate",
        json={"age": 22, "state": "Goa", "registered": True, "verified": False},
    )
    assert response.status_code == 200
    assert response.json()["stage"] == "verification"


# ---------------------------------------------------------------------------
# /api/chat
# ---------------------------------------------------------------------------
def test_chat_endpoint_returns_response(monkeypatch):
    monkeypatch.setattr(app_main, "create_session", lambda data: "test-session-id")
    monkeypatch.setattr(app_main, "log_interaction", lambda *args, **kwargs: None)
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

    response = client.post(
        "/api/chat",
        json={
            "user": VALID_PROFILE,
            "message": "How do I register?",
            "session_id": None,
            "history": [],
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["stage"] == "ready_to_vote"
    assert data["response"].startswith("You can register")
    assert data["session_id"] == "test-session-id"
    assert len(data["follow_up_questions"]) == 2


def test_chat_endpoint_rejects_empty_message():
    response = client.post(
        "/api/chat",
        json={
            "user": VALID_PROFILE,
            "message": "   ",
            "session_id": None,
            "history": [],
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Message cannot be empty."


def test_chat_preserves_existing_session_id(monkeypatch):
    """An existing session_id in the request must not be replaced."""
    monkeypatch.setattr(app_main, "create_session", lambda data: "should-not-be-used")
    monkeypatch.setattr(app_main, "log_interaction", lambda *a, **kw: None)
    monkeypatch.setattr(
        app_main,
        "generate_response_bundle",
        lambda ctx: {"response": "ok", "follow_up_questions": []},
    )

    response = client.post(
        "/api/chat",
        json={
            "user": VALID_PROFILE,
            "message": "Hello",
            "session_id": "existing-session",
            "history": [],
        },
    )
    assert response.status_code == 200
    assert response.json()["session_id"] == "existing-session"


def test_chat_endpoint_rejects_missing_user():
    response = client.post(
        "/api/chat",
        json={"message": "Hello", "session_id": None, "history": []},
    )
    assert response.status_code == 422


def test_chat_handles_gemini_fallback(monkeypatch):
    """When Gemini returns an empty response the fallback text must be used."""
    monkeypatch.setattr(app_main, "create_session", lambda data: "sess-fallback")
    monkeypatch.setattr(app_main, "log_interaction", lambda *a, **kw: None)
    monkeypatch.setattr(
        app_main,
        "generate_response_bundle",
        lambda ctx: {"response": "", "follow_up_questions": []},
    )

    response = client.post(
        "/api/chat",
        json={
            "user": VALID_PROFILE,
            "message": "Help",
            "session_id": None,
            "history": [],
        },
    )
    assert response.status_code == 200
    # Fallback text is non-empty
    assert len(response.json()["response"]) > 0


# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------
def test_api_routes_set_x_frame_deny():
    """Non-doc API routes must deny framing."""
    response = client.post("/api/evaluate", json=VALID_PROFILE)
    assert response.headers.get("x-frame-options") == "DENY"


def test_api_routes_set_nosniff():
    response = client.get("/health")
    assert response.headers.get("x-content-type-options") == "nosniff"


def test_api_routes_set_hsts():
    """Strict-Transport-Security must be present on API routes."""
    response = client.post("/api/evaluate", json=VALID_PROFILE)
    assert "max-age" in response.headers.get("strict-transport-security", "")
