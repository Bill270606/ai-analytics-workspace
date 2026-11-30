"""Central settings for the whole app.

Every module reads paths, limits and model ids from here instead of hard-coding them.
Secrets such as ANTHROPIC_API_KEY come from environment variables. During development
they are loaded from a local .env file, which is git-ignored, so they never appear in code.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Project root = the folder that contains this config/ folder.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load BASE_DIR/.env into os.environ. Real environment variables win over the file,
# which is what we want on a server where secrets are set by the hosting platform.
load_dotenv(BASE_DIR / ".env", override=False)

# Runtime data (database + uploaded files). Git-ignored.
# On a server, mount a persistent disk (Docker volume) at this folder so data survives restarts.
STORAGE_DIR = BASE_DIR / "storage"
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", STORAGE_DIR / "app.db"))
COMPANIES_DIR = STORAGE_DIR / "companies"
SCHEMA_PATH = BASE_DIR / "db" / "schema.sql"

# Upload rules, checked in core/data/loader.py (Phase 4).
ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
MAX_UPLOAD_MB = 50  # keep in sync with server.maxUploadSize in .streamlit/config.toml

# Login protection: after this many wrong passwords for one email, wait LOCKOUT_MINUTES.
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 5

# Deployment helpers (Phase 10).
# SEED_DEMO_DATA=true creates a demo company with the sample data when the database is empty.
# Useful on free hosts whose disk is wiped on restart (e.g. Streamlit Community Cloud).
SEED_DEMO_DATA = os.getenv("SEED_DEMO_DATA", "false").strip().lower() in ("1", "true", "yes")
DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "demo-password")

# Claude models (used from Phase 7).
CHAT_MODEL = os.getenv("CHAT_MODEL", "claude-opus-5-5")
CHAT_EFFORT = os.getenv("CHAT_EFFORT", "medium")  # low | medium | high | xhigh | max
REPORT_MODEL = os.getenv("REPORT_MODEL", "claude-opus-5-5")
MAX_TOOL_CALLS_PER_QUESTION = 10

APP_NAME = "AI Analytics Workspace"


class MissingApiKeyError(RuntimeError):
    """Raised when the AI agent is used but no API key is configured."""


def get_anthropic_api_key() -> str:
    """Return the Claude API key, or raise a clear error if it is missing.

    Only agent/client.py should call this. The key is never passed to the UI.
    """
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise MissingApiKeyError(
            "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key."
        )
    return key


def has_anthropic_api_key() -> bool:
    """True if a key is configured. Safe to show in the UI (does not reveal the key)."""
    return bool(os.getenv("ANTHROPIC_API_KEY", "").strip())
