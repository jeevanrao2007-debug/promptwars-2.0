"""Extended tests for gemini_service — GeminiAdapter and fallback paths."""

import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from unittest.mock import MagicMock, patch  # noqa: E402

from services.gemini_service import (  # noqa: E402
    INTENT_LABELS,
    MODEL_NAME,
    TEMPERATURE,
    GeminiAdapter,
    _get_client,
    generate_response,
    generate_response_bundle,
)


def test_gemini_client_returns_none_without_api_key():
    with patch.dict(os.environ, {}, clear=True):
        with patch("services.gemini_service.genai", None):
            with patch("services.gemini_service._client", None):
                client = _get_client()
                assert client is None


def test_gemini_model_constants():
    assert MODEL_NAME == "gemini-1.5-flash"
    assert TEMPERATURE == 0.3
    assert isinstance(MODEL_NAME, str)
    assert isinstance(TEMPERATURE, float)


def test_intent_labels_defined():
    assert "ELIGIBILITY" in INTENT_LABELS
    assert "REGISTER" in INTENT_LABELS
    assert "VERIFY" in INTENT_LABELS
    assert "VOTE" in INTENT_LABELS
    assert "GENERAL" in INTENT_LABELS
    assert len(INTENT_LABELS) == 5


def test_gemini_service_handles_missing_dependencies():
    with patch("services.gemini_service.genai", None):
        with patch("services.gemini_service._client", None):
            client = _get_client()
            assert client is None


# ---------------------------------------------------------------------------
# GeminiAdapter unit tests
# ---------------------------------------------------------------------------

SAMPLE_CONTEXT = {
    "stage": "registration",
    "message": "How do I register?",
    "readiness_score": 30,
    "decision_checklist": ["[NO] Registered"],
    "user_profile": {"age": 22, "state": "Delhi", "registered": False, "verified": False},
    "state": "Delhi",
    "checklist": ["Fill Form 6"],
    "next_steps": ["Apply online at voters.eci.gov.in"],
    "links": ["https://voters.eci.gov.in"],
    "history": [],
}


def test_adapter_fallback_when_no_client():
    adapter = GeminiAdapter(None)
    result = adapter.generate_response_bundle(SAMPLE_CONTEXT)
    assert isinstance(result["response"], str)
    assert len(result["response"]) > 0
    assert isinstance(result["follow_up_questions"], list)


def test_adapter_fallback_when_context_not_dict():
    adapter = GeminiAdapter(None)
    result = adapter.generate_response_bundle("not a dict")
    assert isinstance(result["response"], str)


def test_adapter_uses_gemini_when_client_available():
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.text = '{"response": "Register at voters.eci.gov.in", "follow_up_questions": ["Q1", "Q2"]}'
    mock_client.models.generate_content.return_value = mock_response

    with patch("services.gemini_service.types") as mock_types:
        mock_types.GenerateContentConfig.return_value = {}
        adapter = GeminiAdapter(mock_client)
        result = adapter.generate_response_bundle(SAMPLE_CONTEXT)

    assert "Register" in result["response"]
    assert len(result["follow_up_questions"]) >= 2


def test_adapter_handles_gemini_exception():
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = RuntimeError("API error")

    with patch("services.gemini_service.types") as mock_types:
        mock_types.GenerateContentConfig.return_value = {}
        adapter = GeminiAdapter(mock_client)
        result = adapter.generate_response_bundle(SAMPLE_CONTEXT)

    # Should fall back gracefully
    assert isinstance(result["response"], str)
    assert len(result["response"]) > 0


def test_adapter_handles_invalid_json_response():
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.text = "Not valid JSON at all"
    mock_client.models.generate_content.return_value = mock_response

    with patch("services.gemini_service.types") as mock_types:
        mock_types.GenerateContentConfig.return_value = {}
        adapter = GeminiAdapter(mock_client)
        result = adapter.generate_response_bundle(SAMPLE_CONTEXT)

    assert isinstance(result["response"], str)
    assert isinstance(result["follow_up_questions"], list)


def test_generate_response_returns_string():
    with patch("services.gemini_service._get_client", return_value=None):
        result = generate_response(SAMPLE_CONTEXT)
    assert isinstance(result, str)


def test_generate_response_bundle_returns_dict():
    with patch("services.gemini_service._get_client", return_value=None):
        result = generate_response_bundle(SAMPLE_CONTEXT)
    assert "response" in result
    assert "follow_up_questions" in result
