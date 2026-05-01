from modules import verification


def test_get_verification_guidance_returns_dict():
    result = verification.get_guidance()
    assert isinstance(result, dict)
    assert "checklist" in result
    assert "next_steps" in result
    assert "links" in result


def test_verification_mentions_epic_or_electoral():
    result = verification.get_guidance()
    checklist = " ".join(result.get("checklist", [])).lower()
    assert "epic" in checklist or "electoral" in checklist
