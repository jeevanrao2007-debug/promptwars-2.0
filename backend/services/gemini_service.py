import logging
import os
import re
from typing import Any, cast

from services.gemini_helpers import (
    build_response_prompt as helper_build_response_prompt,
)
from services.gemini_helpers import detect_intent as helper_detect_intent
from services.gemini_helpers import extract_json_object as helper_extract_json_object
from services.gemini_helpers import extract_text as helper_extract_text
from services.gemini_helpers import fallback_response as helper_fallback_response
from services.gemini_helpers import (
    get_fallback_follow_up_questions as helper_get_fallback_follow_up_questions,
)
from services.gemini_helpers import (
    sanitize_follow_up_questions as helper_sanitize_follow_up_questions,
)

genai: Any | None = None
types: Any | None = None

try:
    from google import genai  # type: ignore
    from google.genai import types  # type: ignore
except ImportError:  # pragma: no cover
    genai = None
    types = None

logger = logging.getLogger("matdata-sahayak")
_JSON_OBJECT_PATTERN = re.compile(r"\{[\s\S]*\}")


MODEL_NAME = "gemini-1.5-flash"
TEMPERATURE = 0.3
INTENT_LABELS = {"ELIGIBILITY", "REGISTER", "VERIFY", "VOTE", "GENERAL"}
UNRELATED_RESPONSE = "Please contact ECI helpline 1950 for assistance."
MAX_FOLLOW_UP_QUESTIONS = 3
_client = None


def _get_client() -> Any | None:
    """Create and cache a Gemini client from the configured environment variable.

    Returns:
        Any | None: Initialized Gemini client or None if unavailable.
    """
    global _client

    if _client is not None:
        return _client

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or genai is None:
        return None

    try:
        _client = genai.Client(api_key=api_key)
        return _client
    except Exception as exc:
        logger.error(
            {
                "event": "gemini_client_init_error",
                "error": str(exc)[:200],
            }
        )
        return None


def _extract_text(response: Any) -> str:
    """Extract text safely from a Gemini response object.

    Args:
        response (Any): Gemini response object.

    Returns:
        str: Normalized response text.
    """
    text = getattr(response, "text", "")
    return text.strip() if isinstance(text, str) else ""


def _format_history(history: Any) -> str:
    """Format recent conversation history into a readable prompt block.

    Args:
        history (Any): Raw conversation history items.

    Returns:
        str: Prompt-friendly history block.
    """
    if not isinstance(history, list):
        return "No prior conversation."

    formatted_messages = []
    for item in history[-10:]:
        if isinstance(item, dict):
            role = item.get("role", "user")
            content = item.get("message") or item.get("content") or ""
            formatted_messages.append(f"{role}: {content}")
        else:
            formatted_messages.append(str(item))

    return (
        "\n".join(formatted_messages)
        if formatted_messages
        else "No prior conversation."
    )


def _normalize_items(items: Any) -> list[str]:
    """Normalize prompt list values into readable strings.

    Args:
        items (Any): Raw list-like values.

    Returns:
        list[str]: Cleaned list of strings.
    """
    if not isinstance(items, list):
        return []
    return [str(item).strip() for item in items if str(item).strip()]


def _deduplicate_strings(items: list[str]) -> list[str]:
    """Return values in insertion order without duplicates (case-insensitive).

    Args:
        items (list[str]): Input strings.

    Returns:
        list[str]: Deduplicated strings in insertion order.
    """
    unique_items = []
    seen = set()

    for item in items:
        normalized_key = item.casefold()
        if normalized_key in seen:
            continue
        seen.add(normalized_key)
        unique_items.append(item)

    return unique_items


def _format_items(items: Any, empty_message: str) -> str:
    """Format list-like values as bullet lines for prompt context.

    Args:
        items (Any): Raw list-like values.
        empty_message (str): Fallback message when list is empty.

    Returns:
        str: Bullet-formatted list or fallback message.
    """
    normalized_items = _normalize_items(items)
    return "\n".join(f"- {item}" for item in normalized_items) or f"- {empty_message}"


def _build_user_profile_summary(context: Any) -> str:
    """Build a concise user profile summary for personalized Gemini responses.

    Args:
        context (Any): Request context containing user profile fields.

    Returns:
        str: Multi-line summary of user details.
    """
    if not isinstance(context, dict):
        return "No user profile provided."

    user_profile = context.get("user_profile")
    if not isinstance(user_profile, dict):
        user_profile = {}

    age = user_profile.get("age", "unknown")
    state = context.get("state") or user_profile.get("state") or "unknown"
    registered = user_profile.get("registered", "unknown")
    verified = user_profile.get("verified", "unknown")
    readiness_score = context.get("readiness_score", "unknown")

    return (
        f"Age: {age}\n"
        f"State/UT: {state}\n"
        f"Registered: {registered}\n"
        f"Verified: {verified}\n"
        f"Readiness score: {readiness_score}"
    )


# Intent guidance handled in `gemini_helpers.get_intent_guidance`


# Fallback follow-up questions handled in
# `gemini_helpers.get_fallback_follow_up_questions`


# Follow-up sanitization provided by `gemini_helpers.sanitize_follow_up_questions`


# JSON extraction and parsing handled in `gemini_helpers.extract_json_object`


# Intent detection, prompt building, and fallback response logic moved to
# `gemini_helpers` to improve testability and reduce duplication.


def generate_response_bundle(context: Any) -> dict[str, Any]:
    """Generate reply text and follow-up questions in one Gemini call.

    This function delegates to `GeminiAdapter` which can be instantiated with a
    concrete Gemini client (from the `genai` SDK) for easier testing and
    dependency injection. The module-level behavior remains unchanged.
    """
    client = _get_client()
    adapter = GeminiAdapter(client)
    return adapter.generate_response_bundle(context)


class GeminiAdapter:
    """Wrapper around a low-level Gemini client to isolate external calls.

    The adapter preserves the original behavior but makes it possible to pass
    a mocked client into tests or other callers.
    """

    def __init__(self, client: Any | None):
        self.client = client

    def generate_response_bundle(self, context: Any) -> dict[str, Any]:
        stage = (
            context.get("stage", "general") if isinstance(context, dict) else "general"
        )
        message = (
            str(context.get("message", "")).strip() if isinstance(context, dict) else ""
        )
        intent = helper_detect_intent(message)
        fallback_text = helper_fallback_response(context)
        fallback_questions = helper_get_fallback_follow_up_questions(stage, intent)

        # Fall back to deterministic guidance when Gemini is unavailable.
        if self.client is None or not isinstance(context, dict):
            return {
                "response": fallback_text,
                "follow_up_questions": fallback_questions,
            }

        history = _format_history(context.get("history", []))

        system_instruction = (
            "You are Matdata Sahayak, a helpful assistant for Indian election "
            "process education. "
            "Answer questions about voter eligibility, registration, "
            "verification, voting, polling booths, official ECI portals, "
            "documents, EPIC, voter status, election-day preparation, and "
            "closely related civic voting topics in India. "
            f"Only if the user asks about a clearly unrelated topic, reply "
            f"with exactly: {UNRELATED_RESPONSE} "
            "Personalize the answer using the user's age, state, "
            "registration status, verification status, readiness score, "
            "stage, and conversation history. "
            "Keep responses concise, friendly, authoritative, and "
            "grounded in the provided guidance. "
            "Avoid a rigid template feel and vary phrasing naturally based "
            "on the user's intent. "
            "Do not use raw headings like 'Checklist' or 'Next steps' "
            "unless the user asks for them. "
            "Output strictly valid JSON with response and follow_up_questions "
            "fields only."
        )
        prompt = helper_build_response_prompt(message, stage, intent, context, history)

        try:
            types_module = cast(Any, types)
            response = self.client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=types_module.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=TEMPERATURE,
                ),
            )
            text = helper_extract_text(response)
            parsed = helper_extract_json_object(text)

            if parsed:
                response_text = str(parsed.get("response", "")).strip() or fallback_text
                questions = helper_sanitize_follow_up_questions(
                    parsed.get("follow_up_questions", []),
                    fallback_questions,
                    UNRELATED_RESPONSE,
                    MAX_FOLLOW_UP_QUESTIONS,
                )
                return {
                    "response": response_text,
                    "follow_up_questions": questions,
                }

            fallback_questions_from_text = helper_sanitize_follow_up_questions(
                [], fallback_questions, UNRELATED_RESPONSE, MAX_FOLLOW_UP_QUESTIONS
            )
            return {
                "response": text or fallback_text,
                "follow_up_questions": fallback_questions_from_text,
            }
        except Exception as exc:
            logger.error(
                {
                    "event": "gemini_response_error",
                    "error": str(exc)[:200],
                    "message_preview": message[:100],
                    "stage": stage,
                }
            )
            return {
                "response": fallback_text,
                "follow_up_questions": fallback_questions,
            }


def generate_response(context: Any) -> str:
    """Return a text-only response for legacy callers.

    Args:
        context (Any): Request context with guidance and history.

    Returns:
        str: Response text.
    """
    return str(generate_response_bundle(context).get(
        "response", helper_fallback_response(context)
    ))
