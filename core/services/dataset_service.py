"""Dataset use cases: upload, load, map columns, clean with approval.

This is the only place that touches both the database and the files in storage/.
Every function takes company_id from the logged-in session and checks ownership.

File layout:
    storage/companies/<company_id>/datasets/<dataset_id>/original.csv   (read-only, never changed)
    storage/companies/<company_id>/datasets/<dataset_id>/v2.parquet      (approved cleaned version)
"""

import json
import os
import stat
import sqlite3
from pathlib import Path

import pandas as pd

from config import settings
from core.data import cleaning, loader, profiler, schema
from db import repositories as repo


def _company_dir(company_id: int) -> Path:
    return settings.COMPANIES_DIR / str(int(company_id))


def _safe_path(company_id: int, stored_path: str) -> Path:
    """Resolve a stored path and refuse anything outside this company's folder."""
    path = (settings.BASE_DIR / stored_path).resolve()
    if not path.is_relative_to(_company_dir(company_id).resolve()):
        raise PermissionError("This file does not belong to your company.")
    return path


def _relative(path: Path) -> str:
    return str(path.resolve().relative_to(settings.BASE_DIR.resolve()))


def upload_dataset(conn: sqlite3.Connection, company_id: int, user_id: int | None,
                   filename: str, data: bytes) -> int:
    """Validate, store the original file untouched, create version 1 and its quality report.

    Returns the new dataset id. Raises loader.DatasetValidationError for bad files.
    """
    ext = loader.validate_upload(filename, len(data))
    df = loader.read_table(data, ext)  # parse first: a broken file is never stored

    dataset_id = repo.add_dataset(conn, company_id, Path(filename).name, "", user_id)
    folder = _company_dir(company_id) / "datasets" / str(dataset_id)
    folder.mkdir(parents=True, exist_ok=True)

    # The original name is kept only in the database; on disk we use a fixed safe name.
    original = folder / f"original{ext}"
    original.write_bytes(data)
    os.chmod(original, stat.S_IRUSR | stat.S_IRGRP)  # read-only: nobody edits the original

    repo.set_dataset_path(conn, company_id, dataset_id, _relative(original))
    version = repo.add_version(conn, company_id, dataset_id, _relative(original))
    _store_report(conn, company_id, dataset_id, version, df)
    repo.log_action(conn, company_id, user_id, "upload_dataset", f"{filename} ({len(df)} rows)")
    return dataset_id


def load_dataframe(conn: sqlite3.Connection, company_id: int, dataset_id: int,
                   version: int | None = None) -> pd.DataFrame:
    """Read a dataset version (latest by default) as raw columns."""
    row = repo.get_version(conn, company_id, dataset_id, version)
    if row is None:
        raise PermissionError("Dataset not found for this company.")
    path = _safe_path(company_id, row["path"])
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    return loader.read_table(path.read_bytes(), path.suffix)


def load_standard_dataframe(conn: sqlite3.Connection, company_id: int, dataset_id: int) -> pd.DataFrame:
    """Latest version with the column mapping applied (standard names and types).

    This is what the dashboard (Phase 5) and the agent tools (Phase 6) will use.
    """
    row = repo.get_version(conn, company_id, dataset_id)
    if row is None or not row["column_mapping"]:
        raise ValueError("Map the columns of this dataset first (Data Management page).")
    df = load_dataframe(conn, company_id, dataset_id)
    return schema.apply_mapping(df, json.loads(row["column_mapping"]))


def get_quality_report(conn: sqlite3.Connection, company_id: int, dataset_id: int) -> dict:
    row = repo.get_version(conn, company_id, dataset_id)
    report = repo.get_quality_report(conn, company_id, row["id"]) if row else None
    if report is None:
        df = load_dataframe(conn, company_id, dataset_id)
        return _store_report(conn, company_id, dataset_id, row["version"], df)
    return json.loads(report["report_json"])


def save_mapping(conn: sqlite3.Connection, company_id: int, user_id: int | None,
                 dataset_id: int, mapping: dict[str, str]) -> list[str]:
    """Validate and save a column mapping on the latest version. Returns errors (empty = saved)."""
    df = load_dataframe(conn, company_id, dataset_id)
    mapping = {k: v for k, v in mapping.items() if v}
    errors = schema.validate_mapping(mapping, list(df.columns))
    if errors:
        return errors
    row = repo.get_version(conn, company_id, dataset_id)
    repo.set_column_mapping(conn, company_id, row["id"], json.dumps(mapping))
    repo.log_action(conn, company_id, user_id, "save_column_mapping", json.dumps(mapping))
    # Re-run the quality report so it now includes business rules (negative revenue, ...).
    _store_report(conn, company_id, dataset_id, row["version"], df)
    return []


def get_mapping(conn: sqlite3.Connection, company_id: int, dataset_id: int) -> dict[str, str]:
    row = repo.get_version(conn, company_id, dataset_id)
    return json.loads(row["column_mapping"]) if row and row["column_mapping"] else {}


def propose_cleaning(conn: sqlite3.Connection, company_id: int, dataset_id: int) -> list[cleaning.CleaningOperation]:
    df = load_dataframe(conn, company_id, dataset_id)
    return cleaning.propose_operations(df, get_quality_report(conn, company_id, dataset_id))


def apply_cleaning(conn: sqlite3.Connection, company_id: int, user_id: int | None, dataset_id: int,
                   approved: list[cleaning.CleaningOperation],
                   rejected: list[cleaning.CleaningOperation]) -> int:
    """Apply ONLY the approved operations and save the result as a new version.

    The previous version (and the original file) stay on disk unchanged.
    Every decision, approved or rejected, is recorded. Returns the new version number.
    """
    if not approved:
        raise ValueError("No operations were approved.")
    current = repo.get_version(conn, company_id, dataset_id)
    df = load_dataframe(conn, company_id, dataset_id)
    cleaned = cleaning.apply_operations(df, approved)

    folder = _company_dir(company_id) / "datasets" / str(dataset_id)
    new_number = current["version"] + 1
    path = folder / f"v{new_number}.parquet"
    cleaned.to_parquet(path, index=False)

    version = repo.add_version(conn, company_id, dataset_id, _relative(path),
                               column_mapping=current["column_mapping"], parent_version=current["version"])
    for op in approved:
        repo.record_cleaning_decision(conn, company_id, dataset_id, user_id, op.op_type,
                                      json.dumps(op.params), "applied")
    for op in rejected:
        repo.record_cleaning_decision(conn, company_id, dataset_id, user_id, op.op_type,
                                      json.dumps(op.params), "rejected")
    _store_report(conn, company_id, dataset_id, version, cleaned)
    repo.log_action(conn, company_id, user_id, "apply_cleaning",
                    f"dataset {dataset_id}: v{current['version']} -> v{version}, {len(approved)} operations")
    return version


def _store_report(conn, company_id, dataset_id, version, df) -> dict:
    report = profiler.profile_dataframe(df)
    row = repo.get_version(conn, company_id, dataset_id, version)
    mapping = json.loads(row["column_mapping"]) if row["column_mapping"] else None
    if mapping:
        report["business_issues"] = schema.business_rule_issues(schema.apply_mapping(df, mapping))
    repo.save_quality_report(conn, row["id"], json.dumps(report))
    return report
