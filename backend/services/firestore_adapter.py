import logging
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger("matdata-sahayak")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_string(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _to_iso_timestamp(value: Any) -> str | None:
    if hasattr(value, "isoformat"):
        try:
            return str(value.isoformat())
        except Exception:
            return None
    return None


class FirestoreAdapter:
    """Adapter wrapping a Firestore-like client for easier testing and DI."""

    def __init__(self, db_client: Any | None):
        self.db = db_client

    def create_session(self, data: Any) -> str | None:
        if self.db is None:
            return None

        session_payload = {
            "user_profile": self._normalize_user_profile(data),
            "created_at": _utc_now(),
        }

        try:
            document_ref = self.db.collection("sessions").document()
            document_ref.set(session_payload)
            return str(document_ref.id)
        except Exception as exc:
            logger.error(
                {"event": "firebase_create_session_failure", "error": str(exc)[:200]}
            )
            return None

    def log_interaction(self, session_id: Any, data: Any) -> str | None:
        if self.db is None:
            return None

        safe_session_id = _as_string(session_id).strip()
        if not safe_session_id:
            return None

        interaction_payload = self._normalize_interaction(data)

        try:
            document_ref = (
                self.db.collection("sessions")
                .document(safe_session_id)
                .collection("interactions")
                .document()
            )
            document_ref.set(interaction_payload)
            return str(document_ref.id)
        except Exception as exc:
            logger.error(
                {
                    "event": "firebase_log_interaction_failure",
                    "session_id": safe_session_id,
                    "error": str(exc)[:200],
                }
            )
            return None

    def get_session_summary(self, session_id: Any) -> dict[str, Any]:
        safe_session_id = _as_string(session_id).strip()
        summary: dict[str, Any] = {
            "session_id": safe_session_id,
            "source": "unavailable",
            "user_profile": {},
            "created_at": None,
            "interactions_count": 0,
            "interactions": [],
            "note": "Firebase is unavailable.",
        }

        if not safe_session_id:
            summary["source"] = "invalid"
            summary["note"] = "Session ID is required."
            return summary

        if self.db is None:
            return summary

        try:
            session_ref = self.db.collection("sessions").document(safe_session_id)
            session_snapshot = session_ref.get()
        except Exception as exc:
            summary["source"] = "error"
            summary["note"] = f"Session lookup failed: {exc.__class__.__name__}"
            logger.error(
                {
                    "event": "firebase_session_lookup_error",
                    "session_id": safe_session_id,
                    "error": str(exc)[:200],
                }
            )
            return summary

        if not getattr(session_snapshot, "exists", False):
            summary["source"] = "not_found"
            summary["note"] = "Session was not found in Firebase."
            return summary

        session_payload = _as_dict(session_snapshot.to_dict())

        interactions: list[dict[str, Any]] = []
        try:
            interaction_stream = (
                session_ref.collection("interactions").order_by("timestamp").stream()
            )
        except Exception:
            interaction_stream = session_ref.collection("interactions").stream()

        for index, document in enumerate(interaction_stream):
            if index >= 25:
                break
            payload = _as_dict(document.to_dict())
            interactions.append(
                {
                    "message": _as_string(payload.get("message")),
                    "response": _as_string(payload.get("response")),
                    "stage": _as_string(payload.get("stage")),
                    "timestamp": _to_iso_timestamp(payload.get("timestamp")),
                }
            )

        summary.update(
            {
                "source": "firebase",
                "user_profile": _as_dict(session_payload.get("user_profile")),
                "created_at": _to_iso_timestamp(session_payload.get("created_at")),
                "interactions_count": len(interactions),
                "interactions": interactions,
                "note": "Session summary loaded from Firebase.",
            }
        )

        return summary

    def _normalize_user_profile(self, data: Any) -> dict[str, Any]:
        payload = _as_dict(data)
        user_profile = _as_dict(payload.get("user_profile") or payload.get("user"))

        return {
            "age": user_profile.get("age"),
            "state": _as_string(user_profile.get("state")),
            "registered": bool(user_profile.get("registered", False)),
            "verified": bool(user_profile.get("verified", False)),
        }

    def _normalize_interaction(self, data: Any) -> dict[str, Any]:
        payload = _as_dict(data)

        return {
            "message": _as_string(payload.get("message")),
            "response": _as_string(payload.get("response")),
            "stage": _as_string(payload.get("stage")),
            "timestamp": _utc_now(),
        }
