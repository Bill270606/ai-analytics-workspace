"""Phase 3 checks: schema, password hashing, tenant isolation."""

import sqlite3

import pytest

from db import repositories as repo
from db.connection import init_db

EXPECTED_TABLES = {
    "companies", "users", "datasets", "dataset_versions", "quality_reports",
    "cleaning_operations", "chat_sessions", "chat_messages", "analysis_plans",
    "reports", "audit_log",
}


def test_all_tables_created(conn):
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert EXPECTED_TABLES <= names


def test_init_db_is_safe_to_run_twice(db_path):
    init_db(db_path)  # must not raise "table already exists"


def test_password_is_hashed_and_checked(conn):
    company = repo.create_company(conn, "Acme")
    repo.create_user(conn, company, "Ann@Acme.com", "s3cret!")
    stored = conn.execute("SELECT password_hash FROM users").fetchone()["password_hash"]
    assert "s3cret!" not in stored
    assert repo.authenticate(conn, "ann@acme.com", "s3cret!") is not None
    assert repo.authenticate(conn, "ann@acme.com", "wrong") is None


def test_company_cannot_see_other_company_dataset(conn):
    a = repo.create_company(conn, "Company A")
    b = repo.create_company(conn, "Company B")
    ds_b = repo.add_dataset(conn, b, "sales.csv", "storage/companies/2/datasets/1/original.csv")

    assert repo.get_dataset(conn, b, ds_b) is not None
    assert repo.get_dataset(conn, a, ds_b) is None          # A asks for B's dataset -> nothing
    assert repo.list_datasets(conn, a) == []


def test_foreign_keys_are_enforced(conn):
    with pytest.raises(sqlite3.IntegrityError):
        repo.add_dataset(conn, 999, "x.csv", "x")            # company 999 does not exist
