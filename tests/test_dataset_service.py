"""Phase 4 end-to-end checks through the service layer (database + files)."""

from pathlib import Path

import pytest

from config import settings
from core.data.loader import DatasetValidationError
from core.services import dataset_service as svc
from db import repositories as repo

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "company_a_sales.csv"


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    """Write uploaded files under a temporary folder instead of the real storage/."""
    monkeypatch.setattr(settings, "BASE_DIR", tmp_path)
    monkeypatch.setattr(settings, "COMPANIES_DIR", tmp_path / "storage" / "companies")


@pytest.fixture
def two_companies(conn):
    a = repo.create_company(conn, "A")
    b = repo.create_company(conn, "B")
    return a, b


def test_upload_keeps_original_bytes_and_creates_v1(conn, two_companies):
    a, _ = two_companies
    data = SAMPLE.read_bytes()
    ds = svc.upload_dataset(conn, a, None, "sales.csv", data)
    original = settings.BASE_DIR / repo.get_dataset(conn, a, ds)["original_path"]
    assert original.read_bytes() == data
    assert [v["version"] for v in repo.list_versions(conn, a, ds)] == [1]
    assert svc.get_quality_report(conn, a, ds)["duplicate_rows"] == 20


def test_broken_file_is_not_stored(conn, two_companies):
    a, _ = two_companies
    with pytest.raises(DatasetValidationError):
        svc.upload_dataset(conn, a, None, "bad.csv", b"only_header\n")
    assert repo.list_datasets(conn, a) == []


def test_other_company_cannot_load_dataset(conn, two_companies):
    a, b = two_companies
    ds = svc.upload_dataset(conn, a, None, "sales.csv", SAMPLE.read_bytes())
    with pytest.raises(PermissionError):
        svc.load_dataframe(conn, b, ds)


def test_cleaning_creates_new_version_and_keeps_previous(conn, two_companies):
    a, _ = two_companies
    ds = svc.upload_dataset(conn, a, None, "sales.csv", SAMPLE.read_bytes())
    original = svc.load_dataframe(conn, a, ds)
    proposals = svc.propose_cleaning(conn, a, ds)
    approved = [p for p in proposals if p.op_type == "drop_duplicates"]
    rejected = [p for p in proposals if p.op_type != "drop_duplicates"]

    new_version = svc.apply_cleaning(conn, a, None, ds, approved, rejected)

    assert new_version == 2
    assert len(svc.load_dataframe(conn, a, ds)) == len(original) - 20
    assert len(svc.load_dataframe(conn, a, ds, version=1)) == len(original)
    statuses = [d["status"] for d in repo.list_cleaning_decisions(conn, a, ds)]
    assert statuses.count("applied") == 1 and statuses.count("rejected") == len(rejected)


def test_mapping_enables_standard_frame(conn, two_companies):
    a, _ = two_companies
    ds = svc.upload_dataset(conn, a, None, "sales.csv", SAMPLE.read_bytes())
    errors = svc.save_mapping(conn, a, None, ds, {"order_date": "Order Date", "revenue": "Sales",
                                                  "cost": "Cost", "quantity": "Qty"})
    assert errors == []
    std = svc.load_standard_dataframe(conn, a, ds)
    assert {"order_date", "revenue", "cost", "profit", "quantity"} <= set(std.columns)
    issues = svc.get_quality_report(conn, a, ds)["business_issues"]
    assert any(i["column"] == "quantity" and i["rule"] == "negative" for i in issues)
