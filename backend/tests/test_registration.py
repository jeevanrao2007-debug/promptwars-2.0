from modules import registration


def test_get_registration_guidance_returns_dict():
    result = registration.get_guidance()
    assert isinstance(result, dict)
    assert "checklist" in result
    assert "next_steps" in result
    assert "links" in result


def test_get_registration_mentions_form6():
    result = registration.get_guidance()
    assert any(
        "Form" in item or "Form 6" in item for item in result.get("checklist", [])
    )
