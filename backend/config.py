"""Centralized environment configuration with startup validation.

Validates required environment variables at import time and logs
warnings for missing optional configuration.
"""

import logging
import os

logger = logging.getLogger("matdata-sahayak")

GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
FIREBASE_CREDENTIALS_PATH: str = os.getenv("FIREBASE_CREDENTIALS_PATH", "")
CORS_ORIGINS_ENV: str = os.getenv("CORS_ORIGINS", "")
CORS_ALLOW_ORIGIN_REGEX_ENV: str = os.getenv("CORS_ALLOW_ORIGIN_REGEX", "")
PORT: int = int(os.getenv("PORT", "8080"))


def validate_environment() -> list[str]:
    """Check required environment variables and return a list of warnings.

    Returns:
        list[str]: Warning messages for missing or invalid configuration.
    """
    warnings: list[str] = []

    if not GEMINI_API_KEY:
        warnings.append(
            "GEMINI_API_KEY is not set. AI responses will use fallback mode."
        )

    if not FIREBASE_CREDENTIALS_PATH:
        warnings.append(
            "FIREBASE_CREDENTIALS_PATH is not set. "
            "Using Application Default Credentials or fallback mode."
        )

    for warning in warnings:
        logger.warning({"event": "config_validation", "message": warning})

    return warnings
