from modules import eligibility


def test_get_eligibility_guidance_returns_dict():
    result = eligibility.get_guidance()
    assert isinstance(result, dict)
    assert "checklist" in result
    assert "next_steps" in result
    assert "links" in result


def test_get_eligibility_guidance_contains_items():
    result = eligibility.get_guidance()
    assert isinstance(result["checklist"], list)
    assert len(result["checklist"]) > 0
