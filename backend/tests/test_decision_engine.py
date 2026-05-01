from decision_engine import determine_stage
from models import UserProfile


def test_registered_and_verified_is_ready_to_vote():
    user = UserProfile(age=30, state="Karnataka", registered=True, verified=True)
    result = determine_stage(user)

    assert result["stage"] == "ready_to_vote"
    assert result["readiness_score"] == 100
    assert "Carry valid ID" in result["next_steps"]


def test_unregistered_user_is_in_registration_stage():
    user = UserProfile(age=25, state="Maharashtra", registered=False, verified=False)
    result = determine_stage(user)

    assert result["stage"] == "registration"
    assert result["readiness_score"] == 30
    assert "Fill Form 6" in result["next_steps"][0]


def test_underage_user_is_ineligible():
    user = UserProfile(age=16, state="Tamil Nadu", registered=True, verified=True)
    result = determine_stage(user)

    assert result["stage"] == "ineligible"
    assert result["readiness_score"] == 70
    assert "Wait until you turn 18" in result["next_steps"]
