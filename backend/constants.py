"""Shared application constants.

Centralised here so that every module pulls from a single source of truth.
"""

DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000,"
    "http://localhost:5173,"
    "http://localhost:5500,"
    "http://127.0.0.1:3000,"
    "http://127.0.0.1:5173,"
    "http://127.0.0.1:5500"
)

CLOUD_RUN_CORS_ORIGIN_REGEX = r"^https://.*\.run\.app$"
MAX_HISTORY_ITEMS = 10
MAX_FOLLOW_UP_QUESTIONS = 3
SESSION_ID_MAX_LENGTH = 160
MAX_MESSAGE_LENGTH = 1000
MAX_STATE_LENGTH = 80

# Rate-limiting defaults (requests per minute)
RATE_LIMIT_CHAT = "30/minute"
RATE_LIMIT_EVALUATE = "30/minute"
RATE_LIMIT_SESSION = "60/minute"
RATE_LIMIT_HEALTH = "120/minute"
