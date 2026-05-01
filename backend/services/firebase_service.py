import logging
import os
from datetime import datetime, timezone
from threading import Lock
from typing import Any

from services.firestore_adapter import FirestoreAdapter

logger = logging.getLogger("matdata-sahayak")

# Firestore structure:
# sessions/{session_id}
# └── interactions/{interaction_id}
# This hierarchical structure keeps session data and interactions organized.
# System designed to integrate with BigQuery for analytics (future extension).

try:
    import firebase_admin
    from firebase_admin import credentials, firestore
except ImportError:  # pragma: no cover
    firebase_admin = None
    credentials = None
    firestore = None


FIREBASE_CREDENTIALS_ENV = "FIREBASE_CREDENTIALS_PATH"
SESSIONS_COLLECTION = "sessions"
INTERACTIONS_COLLECTION = "interactions"

_db_client = None
_init_error = None
_init_lock = Lock()


def _get_firestore_client() -> Any | None:
    """Initialize and return a shared Firestore client from environment config.

    Returns:
        Any | None: Initialized Firestore client or None if unavailable.
    """
    global _db_client, _init_error

    if _db_client is not None:
        return _db_client

    with _init_lock:
        if _db_client is not None:
            return _db_client

        if firebase_admin is None or credentials is None or firestore is None:
            _init_error = "Firebase Admin SDK is not installed."
            return None

        credential_path = os.getenv(FIREBASE_CREDENTIALS_ENV, "").strip()

        try:
            if not firebase_admin._apps:
                if credential_path:
                    if not os.path.isfile(credential_path):
                        _init_error = (
                            f"{FIREBASE_CREDENTIALS_ENV} does not point to a "
                            "readable file."
                        )
                        return None

                    app_credentials = credentials.Certificate(credential_path)
                    firebase_admin.initialize_app(app_credentials)
                else:
                    firebase_admin.initialize_app()

            _db_client = firestore.client()
            _init_error = None
            return _db_client
        except Exception as exc:
            _init_error = f"Firestore initialization failed: {exc.__class__.__name__}"
            logger.error(
                {
                    "event": "firebase_client_init_failure",
                    "error": str(exc)[:200],
                }
            )
            return None


def _utc_now() -> datetime:
    """Return the current UTC timestamp.

    Returns:
        datetime: Current UTC datetime.
    """
    return datetime.now(timezone.utc)


def _as_dict(value: Any) -> dict[str, Any]:
    """Return a dictionary value or an empty dictionary.

    Args:
        value (Any): Input value.

    Returns:
        dict[str, Any]: Dictionary representation of the input.
    """
    return value if isinstance(value, dict) else {}


def _as_string(value: Any) -> str:
    """Return a safe string value for Firestore writes.

    Args:
        value (Any): Input value.

    Returns:
        str: String representation of the input.
    """
    if value is None:
        return ""
    return str(value)


def _normalize_user_profile(data: Any) -> dict[str, Any]:
    """Build a valid user profile payload for a session document.

    Args:
        data (Any): Input data containing user profile details.

    Returns:
        dict[str, Any]: Normalized user profile.
    """
    payload = _as_dict(data)
    user_profile = _as_dict(payload.get("user_profile") or payload.get("user"))

    return {
        "age": user_profile.get("age"),
        "state": _as_string(user_profile.get("state")),
        "registered": bool(user_profile.get("registered", False)),
        "verified": bool(user_profile.get("verified", False)),
    }


def _normalize_interaction(data: Any) -> dict[str, Any]:
    """Build a valid interaction payload for an interaction document.

    Args:
        data (Any): Input data containing interaction details.

    Returns:
        dict[str, Any]: Normalized interaction record.
    """
    payload = _as_dict(data)

    return {
        "message": _as_string(payload.get("message")),
        "response": _as_string(payload.get("response")),
        "stage": _as_string(payload.get("stage")),
        "timestamp": _utc_now(),
    }


def _to_iso_timestamp(value: Any) -> str | None:
    """Normalize datetime-like values to ISO strings for API responses.

    Args:
        value (Any): Input value (expected datetime).

    Returns:
        str | None: ISO format timestamp or None.
    """
    if hasattr(value, "isoformat"):
        try:
            return str(value.isoformat())
        except Exception:
            return None
    return None


def _build_summary_base(session_id: Any) -> dict[str, Any]:
    """Return the base shape used by the session summary endpoint.

    Args:
        session_id (Any): The ID of the session.

    Returns:
        dict[str, Any]: Initial summary structure.
    """
    return {
        "session_id": _as_string(session_id),
        "source": "unavailable",
        "user_profile": {},
        "created_at": None,
        "interactions_count": 0,
        "interactions": [],
        "note": "Firebase is unavailable.",
    }


def create_session(data: Any) -> str | None:
    """Create a Firestore session document and return its session ID.

    Args:
        data (Any): Initial session data.

    Returns:
        str | None: The created session ID or None.
    """
    db = _get_firestore_client()
    adapter = FirestoreAdapter(db)
    return adapter.create_session(data)  # type: ignore[no-any-return]


def log_interaction(session_id: Any, data: Any) -> str | None:
    """Add an interaction document under the given Firestore session.

    Args:
        session_id (Any): The parent session ID.
        data (Any): Interaction details.

    Returns:
        str | None: The created interaction document ID or None.
    """
    db = _get_firestore_client()
    adapter = FirestoreAdapter(db)
    return adapter.log_interaction(session_id, data)  # type: ignore[no-any-return]


def get_session_summary(session_id: Any) -> dict[str, Any]:
    """Return a session summary from Firestore with graceful service fallbacks.

    Args:
        session_id (Any): The session ID to retrieve.

    Returns:
        dict[str, Any]: Complete session summary with profile and interactions.
    """
    safe_session_id = _as_string(session_id).strip()
    summary = _build_summary_base(safe_session_id)

    if not safe_session_id:
        summary["source"] = "invalid"
        summary["note"] = "Session ID is required."
        return summary

    db = _get_firestore_client()
    adapter = FirestoreAdapter(db)
    return adapter.get_session_summary(session_id)  # type: ignore[no-any-return]
