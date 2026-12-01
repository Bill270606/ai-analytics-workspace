"""Phase 2 check: every package imports and every page file exists."""

import importlib
from pathlib import Path

from config import settings

PACKAGES = [
    "config.settings", "core.services", "core.data", "core.analytics",
    "core.visualization", "core.research", "agent", "agent.tools", "db", "ui",
]
PAGES = [
    "overview", "data_management", "data_quality",
    "business_analytics", "ai_analyst", "reports_history", "company_research",
]


def test_packages_import():
    for name in PACKAGES:
        importlib.import_module(name)


def test_all_six_pages_exist():
    for page in PAGES:
        assert (settings.BASE_DIR / "ui" / "pages" / f"{page}.py").is_file()


def test_storage_is_inside_project():
    assert settings.STORAGE_DIR.parent == settings.BASE_DIR
