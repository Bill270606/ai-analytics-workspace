"""Phase 10 checks: login protection, demo seeding, and production config files."""

import tomllib
from pathlib import Path

import pytest

from config import settings
from core.services import auth_service
from db import repositories as repo
from db.connection import get_connection, init_db
from scripts.seed_demo import seed_demo, seed_if_empty

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def clean_failures():
    auth_service._failures.clear()
    yield
    auth_service._failures.clear()


def test_lockout_after_too_many_wrong_passwords():
    now = 1000.0
    for i in range(settings.MAX_LOGIN_ATTEMPTS - 1):
        auth_service.record_failure("A@x.test", now + i)
    assert auth_service.seconds_locked("a@x.test", now + 10) == 0     # 4 failures: still allowed
    auth_service.record_failure("a@x.test ", now + 10)                  # 5th (case/space ignored)
    assert auth_service.seconds_locked("a@x.test", now + 11) > 0
    assert auth_service.seconds_locked("other@x.test", now + 11) == 0  # other emails unaffected
    # The lock ends after LOCKOUT_MINUTES.
    assert auth_service.seconds_locked("a@x.test", now + 10 + settings.LOCKOUT_MINUTES * 60 + 1) == 0


def test_success_resets_the_counter():
    for _ in range(settings.MAX_LOGIN_ATTEMPTS):
        auth_service.record_failure("a@x.test")
    auth_service.record_success("a@x.test")
    assert auth_service.seconds_locked("a@x.test") == 0


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "BASE_DIR", tmp_path)
    monkeypatch.setattr(settings, "COMPANIES_DIR", tmp_path / "storage" / "companies")
    monkeypatch.setattr(settings, "DATABASE_PATH", tmp_path / "app.db")
    init_db()


def test_seed_demo_creates_a_ready_company_once(workspace):
    assert seed_demo() is True
    assert seed_demo() is False  # running again changes nothing
    with get_connection() as conn:
        user = repo.authenticate(conn, settings.DEMO_EMAIL, settings.DEMO_PASSWORD)
        datasets = repo.list_datasets(conn, user["company_id"])
        assert len(datasets) == 2
        assert all(repo.get_version(conn, user["company_id"], d["id"])["column_mapping"] for d in datasets)


def test_seed_if_empty_respects_the_setting(workspace, monkeypatch):
    monkeypatch.setattr(settings, "SEED_DEMO_DATA", False)
    seed_if_empty()
    with get_connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0] == 0
    monkeypatch.setattr(settings, "SEED_DEMO_DATA", True)
    seed_if_empty()
    with get_connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0] == 1


def test_streamlit_config_matches_app_limits():
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    assert config["server"]["maxUploadSize"] == settings.MAX_UPLOAD_MB
    assert config["server"]["enableXsrfProtection"] is True
    assert config["client"]["showErrorDetails"] != "full"


def test_secrets_never_go_into_the_image_or_git():
    for ignore_file in (".dockerignore", ".gitignore"):
        assert ".env" in (ROOT / ignore_file).read_text().splitlines()
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert "ANTHROPIC_API_KEY" not in dockerfile and "USER appuser" in dockerfile
