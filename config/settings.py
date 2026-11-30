"""Central settings for the whole app.

Every module reads paths, limits and model ids from here instead of hard-coding them.
Secrets such as ANTHROPIC_API_KEY come from environment variables (loaded from .env in Phase 3),
so they never appear in source code.
"""

import os
from pathlib import Path

# Project root = the folder that contains this config/ folder.
BASE_DIR = Path(__file__).resolve().parent.parent

# Runtime data (database + uploaded files). Git-ignored.
STORAGE_DIR = BASE_DIR / "storage"
DATABASE_PATH = STORAGE_DIR / "app.db"
COMPANIES_DIR = STORAGE_DIR / "companies"

# Upload rules, checked in core/data/loader.py (Phase 4).
ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
MAX_UPLOAD_MB = 50

# Claude models (used from Phase 7).
CHAT_MODEL = os.getenv("CHAT_MODEL", "claude-sonnet-5-5")
REPORT_MODEL = os.getenv("REPORT_MODEL", "claude-opus-5-5")
MAX_TOOL_CALLS_PER_QUESTION = 10

APP_NAME = "AI Analytics Workspace"
