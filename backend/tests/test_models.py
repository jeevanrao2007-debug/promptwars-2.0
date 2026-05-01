import pytest
from models import ChatMessage, ChatRequest, UserProfile
from pydantic import ValidationError


def test_user_profile_accepts_valid_data():
    user = UserProfile(age=28, state="Kerala", registered=True, verified=False)
    assert user.age == 28
    assert user.state == "Kerala"
    assert user.registered is True


def test_user_profile_requires_all_fields():
    with pytest.raises(ValidationError):
        UserProfile(state="Kerala", registered=True, verified=False)

    with pytest.raises(ValidationError):
        UserProfile(age=28, registered=True, verified=False)


def test_chat_request_requires_message_and_history():
    user = UserProfile(age=21, state="Goa", registered=False, verified=False)

    # Empty message must be rejected
    with pytest.raises(ValidationError):
        ChatRequest(user=user, message="", session_id=None, history=[])

    # Missing message must be rejected
    with pytest.raises(ValidationError):
        ChatRequest(user=user, session_id=None, history=[])

    # Valid request with a history list should be accepted
    valid = ChatRequest(
        user=user,
        message="Hello",
        session_id=None,
        history=[ChatMessage(role="user", message="Hi")],
    )
    assert len(valid.history) == 1
