import asyncio
import logging
import os
import sys
from collections.abc import Sequence
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request

if TYPE_CHECKING:
    from backend.constants import (
        CLOUD_RUN_CORS_ORIGIN_REGEX,
        DEFAULT_CORS_ORIGINS,
        MAX_HISTORY_ITEMS,
        RATE_LIMIT_CHAT,
        RATE_LIMIT_EVALUATE,
        RATE_LIMIT_HEALTH,
        RATE_LIMIT_SESSION,
    )
    from backend.decision_engine import determine_stage
    from backend.middleware import SecurityHeadersMiddleware, limiter
    from backend.models import (
        ChatRequest,
        ChatResponse,
        EvaluateResponse,
        SessionSummaryResponse,
        UserProfile,
    )
    from backend.modules import eligibility, registration, verification, voting
    from backend.services.firebase_service import (
        create_session,
        get_session_summary,
        log_interaction,
    )
    from backend.services.gemini_service import generate_response_bundle
else:
    try:
        from backend.constants import (
            CLOUD_RUN_CORS_ORIGIN_REGEX,
            DEFAULT_CORS_ORIGINS,
            MAX_HISTORY_ITEMS,
            RATE_LIMIT_CHAT,
            RATE_LIMIT_EVALUATE,
            RATE_LIMIT_HEALTH,
            RATE_LIMIT_SESSION,
        )
        from backend.decision_engine import determine_stage
        from backend.middleware import SecurityHeadersMiddleware, limiter
        from backend.models import (
            ChatRequest,
            ChatResponse,
            EvaluateResponse,
            SessionSummaryResponse,
            UserProfile,
        )
        from backend.modules import eligibility, registration, verification, voting
        from backend.services.firebase_service import (
            create_session,
            get_session_summary,
            log_interaction,
        )
        from backend.services.gemini_service import generate_response_bundle
    except ImportError:
        from constants import (
            CLOUD_RUN_CORS_ORIGIN_REGEX,
            DEFAULT_CORS_ORIGINS,
            MAX_HISTORY_ITEMS,
            RATE_LIMIT_CHAT,
            RATE_LIMIT_EVALUATE,
            RATE_LIMIT_HEALTH,
            RATE_LIMIT_SESSION,
        )
        from decision_engine import determine_stage
        from middleware import SecurityHeadersMiddleware, limiter
        from models import (
            ChatRequest,
            ChatResponse,
            EvaluateResponse,
            SessionSummaryResponse,
            UserProfile,
        )
        from modules import eligibility, registration, verification, voting
        from services.firebase_service import (
            create_session,
            get_session_summary,
            log_interaction,
        )
        from services.gemini_service import generate_response_bundle

# Configure structured logging for Cloud Run observability
# Logs are visible in Google Cloud Logging via Cloud Run
# Using a standard format that Cloud Logging can parse as structured data
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("matdata-sahayak")

# Constants are centralized in backend/constants.py for consistent configuration.


def _get_cors_origins() -> list[str]:
    """Return configured CORS origins for local demo or deployment.

    Returns:
        list[str]: List of allowed origin strings.
    """
    configured_origins = os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    return [
        origin.strip() for origin in configured_origins.split(",") if origin.strip()
    ]


def _get_cors_origin_regex() -> str:
    """Return CORS origin regex for localhost and optional Cloud Run support.

    Returns:
        str: Regex pattern for CORS validation.
    """
    return os.getenv(
        "CORS_ALLOW_ORIGIN_REGEX",
        rf"^https?://(localhost|127\.0\.0\.1)(:\d+)?$|{CLOUD_RUN_CORS_ORIGIN_REGEX}",
    )


# Cloud Run provides auto-scaling and stateless execution for this API.
app = FastAPI(title="Matdata Sahayak - Election Process Education Assistant")

# ---------------------------------------------------------------------------
# Rate limiter (slowapi)
# ---------------------------------------------------------------------------
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ---------------------------------------------------------------------------
# Middleware stack
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://electionedu-494913.web.app"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1000)


# ---------------------------------------------------------------------------
# Startup event — validate environment early
# ---------------------------------------------------------------------------
try:
    from backend.config import validate_environment as _validate_env
except ImportError:
    from config import validate_environment as _validate_env  # type: ignore[no-redef]


@app.on_event("startup")
async def _on_startup() -> None:
    """Log environment validation warnings at startup."""
    try:
        _validate_env()
    except Exception as exc:
        logger.warning(
            {"event": "startup_config_warning", "error": str(exc)[:200]}
        )


@app.get("/health")
@limiter.limit(RATE_LIMIT_HEALTH)
async def health(request: Request) -> dict[str, str]:
    """Return a health status for Cloud Run checks.

    Returns:
        dict[str, str]: Service status.
    """
    # Async endpoint keeps the event loop responsive for concurrent requests.
    logger.info({"event": "health_check", "endpoint": "/health", "method": "GET"})
    return {"status": "ok"}


def _model_to_dict(model: Any) -> dict[str, Any]:
    """Convert a Pydantic model to a dictionary across Pydantic versions.

    Args:
        model (Any): Pydantic model instance.

    Returns:
        dict[str, Any]: Dictionary representation of the model.
    """
    if hasattr(model, "model_dump"):
        return dict(model.model_dump())
    return dict(model.dict())


@lru_cache(maxsize=8)
def _get_guidance_for_stage(stage: str) -> dict[str, list[str]]:
    """Return module guidance for the current election stage.

    Args:
        stage (str): Current voter stage.

    Returns:
        dict[str, list[str]]: Guidance data including next steps and links.
    """
    guidance_by_stage = {
        "ineligible": eligibility.get_guidance,
        "registration": registration.get_guidance,
        "verification": verification.get_guidance,
        "ready_to_vote": voting.get_guidance,
    }
    return guidance_by_stage.get(stage, eligibility.get_guidance)()


def _fallback_chat_response(guidance: dict[str, list[str]]) -> str:
    """Create a fallback response from module next steps.

    Args:
        guidance (dict[str, list[str]]): Guidance data.

    Returns:
        str: Fallback message for the user.
    """
    next_steps = guidance.get("next_steps", [])
    if not next_steps:
        return "Please follow the official Election Commission of India guidance."
    return "\n".join(f"- {step}" for step in next_steps)


def _history_to_dicts(history: Sequence[Any]) -> list[dict[str, Any]]:
    """Normalize bounded chat history into dictionaries for Gemini context.

    Args:
        history (Sequence[Any]): Raw history items.

    Returns:
        list[dict[str, Any]]: List of dictionary-formatted history items.
    """
    history_items = list(history)
    # Limits payload size and improves performance
    history = history_items[-MAX_HISTORY_ITEMS:]
    return [_model_to_dict(item) for item in history]


def _default_follow_up_questions(stage: str) -> list[str]:
    """Return stable follow-up prompts when Gemini suggestions are unavailable.

    Args:
        stage (str): Current voter stage.

    Returns:
        list[str]: Default follow-up questions.
    """
    by_stage = {
        "ineligible": [
            "What can I prepare before I turn 18?",
            "Which documents should I keep ready for registration?",
            "Where can I check official eligibility rules?",
        ],
        "registration": [
            "How do I complete Form 6 online?",
            "What documents are needed for registration?",
            "How can I track my registration status?",
        ],
        "verification": [
            "How do I verify my name in the voter list?",
            "What should I do if my details are wrong?",
            "How can I use EPIC to check status?",
        ],
        "ready_to_vote": [
            "What should I carry on voting day?",
            "How do I find my polling booth?",
            "What are polling hours in my area?",
        ],
    }
    return by_stage.get(stage, by_stage["registration"])


def _normalize_follow_up_questions(items: Any, stage: str) -> list[str]:
    """Sanitize follow-up suggestions for the chat response payload.

    Args:
        items (Any): Raw suggestions from Gemini.
        stage (str): Current voter stage.

    Returns:
        list[str]: Cleaned list of unique follow-up questions.
    """
    if not isinstance(items, list):
        return _default_follow_up_questions(stage)

    normalized = []
    seen: set[str] = set()

    for item in items:
        text = str(item).strip()
        if not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(text)
        if len(normalized) >= 3:
            break

    if len(normalized) < 2:
        fallback = _default_follow_up_questions(stage)
        for item in fallback:
            if item.casefold() not in seen:
                normalized.append(item)
                seen.add(item.casefold())
            if len(normalized) >= 3:
                break

    return normalized


@app.post("/api/evaluate", response_model=EvaluateResponse)
@limiter.limit(RATE_LIMIT_EVALUATE)
async def evaluate_user(request: Request, user: UserProfile) -> EvaluateResponse:
    """Evaluate a user profile and return readiness details.

    Args:
        request (Request): Starlette request (used by rate limiter).
        user (UserProfile): User-provided profile data.

    Returns:
        EvaluateResponse: Calculated stage, score, and next steps.
    """
    # Async endpoint keeps the event loop responsive for concurrent requests.
    # Structured log for incoming request
    logger.info(
        {"event": "evaluate_request", "endpoint": "/api/evaluate", "method": "POST"}
    )

    decision = determine_stage(user)

    # Structured log for decision engine output
    logger.info(
        {
            "event": "decision_output",
            "stage": decision["stage"],
            "score": decision["readiness_score"],
        }
    )

    guidance = _get_guidance_for_stage(decision["stage"])
    session_id = await asyncio.to_thread(
        create_session, {"user_profile": _model_to_dict(user)}
    )

    return EvaluateResponse(
        stage=decision["stage"],
        readiness_score=decision["readiness_score"],
        checklist=decision["checklist"],
        next_steps=guidance.get("next_steps", decision["next_steps"]),
        links=guidance.get("links", []),
        session_id=session_id,
    )


@app.post("/api/chat", response_model=ChatResponse)
@limiter.limit(RATE_LIMIT_CHAT)
async def chat(request: Request, payload: ChatRequest) -> ChatResponse:
    """Generate election guidance and log the interaction when Firebase is available.

    Args:
        request (Request): Starlette request (used by rate limiter).
        payload (ChatRequest): Incoming chat request with history and user profile.

    Returns:
        ChatResponse: AI-generated response and follow-up suggestions.
    """
    # Lightweight normalization keeps request handling fast.
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    # Async endpoint keeps the event loop responsive for concurrent requests.
    # Structured log for incoming chat request
    logger.info(
        {
            "event": "chat_request",
            "endpoint": "/api/chat",
            "method": "POST",
            "message_preview": message[:100],
        }
    )

    decision = determine_stage(payload.user)
    guidance = _get_guidance_for_stage(decision["stage"])
    session_id = payload.session_id.strip() if payload.session_id else None

    if not session_id:
        session_id = await asyncio.to_thread(
            create_session, {"user_profile": _model_to_dict(payload.user)}
        )

    context = {
        "message": message,
        "stage": decision["stage"],
        "readiness_score": decision["readiness_score"],
        "decision_checklist": decision["checklist"],
        "user_profile": _model_to_dict(payload.user),
        "state": payload.user.state,
        "session_id": session_id,
        "checklist": guidance.get("checklist", []),
        "next_steps": guidance.get("next_steps", []),
        "links": guidance.get("links", []),
        # Limited context reduces prompt size, improving latency.
        "history": _history_to_dicts(payload.history),
    }

    # Run the synchronous Gemini SDK call in a thread to avoid blocking the
    # event loop, improving throughput under concurrent load.
    response_bundle = await asyncio.to_thread(generate_response_bundle, context)
    response_text = str(
        response_bundle.get("response", "")
    ).strip() or _fallback_chat_response(guidance)
    follow_up_questions = _normalize_follow_up_questions(
        response_bundle.get("follow_up_questions", []),
        decision["stage"],
    )

    # Structured log for chat response
    logger.info(
        {
            "event": "chat",
            "stage": decision["stage"],
            "response_preview": response_text[:100],
        }
    )

    if session_id:
        try:
            await asyncio.to_thread(
                log_interaction,
                session_id,
                {
                    "message": message,
                    "response": response_text,
                    "stage": decision["stage"],
                    "follow_up_questions": follow_up_questions,
                },
            )
        except Exception as e:
            logger.error(
                {
                    "event": "interaction_log_error",
                    "session_id": session_id,
                    "error": str(e)[:200],
                }
            )

    return ChatResponse(
        response=response_text,
        stage=decision["stage"],
        session_id=session_id,
        follow_up_questions=follow_up_questions,
    )


@app.get("/api/session/{session_id}/summary", response_model=SessionSummaryResponse)
@limiter.limit(RATE_LIMIT_SESSION)
async def session_summary(
    request: Request, session_id: str
) -> SessionSummaryResponse:
    """
    Return a Firebase-backed session summary for demo visibility.

    Args:
        request (Request): Starlette request (used by rate limiter).
        session_id (str): The unique session ID.

    Returns:
        SessionSummaryResponse: Full session details from Firestore.
    """
    logger.info(
        {
            "event": "session_summary",
            "endpoint": "/api/session/{session_id}/summary",
            "method": "GET",
        }
    )
    summary = await asyncio.to_thread(get_session_summary, session_id)
    return SessionSummaryResponse(**summary)
