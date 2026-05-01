from services.gemini_helpers import extract_json_object, sanitize_follow_up_questions


def test_extract_json_object_returns_none_for_empty():
    assert extract_json_object("") is None
    assert extract_json_object(None) is None


def test_extract_json_object_handles_fenced_json_block():
    text = '```json\n{"response": "Hi", "follow_up_questions": ["Q1", "Q2"]}\n```'
    parsed = extract_json_object(text)
    assert isinstance(parsed, dict)
    assert parsed.get("response") == "Hi"


def test_extract_json_object_finds_json_substring():
    text = 'Some preamble text {"response": "Hello"} trailing text'
    parsed = extract_json_object(text)
    assert isinstance(parsed, dict)
    assert parsed.get("response") == "Hello"


def test_extract_json_object_returns_none_when_no_json():
    text = "No json here, just text."
    assert extract_json_object(text) is None


def test_sanitize_follow_up_questions_filters_and_limits():
    defaults = ["Default1", "Default2"]
    items = ["Q1", "q1", "UNRELATED", "A very long question" + "x" * 200]
    # Provide an unrelated_response string and max_questions
    cleaned = sanitize_follow_up_questions(
        items, defaults, unrelated_response="UNRELATED", max_questions=3
    )
    assert isinstance(cleaned, list)
    assert len(cleaned) <= 3
    assert "Q1" in cleaned or "Default1" in cleaned
