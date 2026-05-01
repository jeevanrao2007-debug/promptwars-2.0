from modules import voting


def test_get_voting_guidance_returns_dict():
    result = voting.get_guidance()
    assert isinstance(result, dict)
    assert "checklist" in result
    assert "next_steps" in result
    assert "links" in result


def test_voting_mentions_polling_or_booth():
    result = voting.get_guidance()
    text = " ".join(result.get("next_steps", []) + result.get("checklist", [])).lower()
    assert "poll" in text or "booth" in text or "vot" in text
