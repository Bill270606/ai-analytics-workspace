"""All SQL queries live here.

Rule for tenant isolation: every function that reads or writes company data takes
company_id as a required argument and puts it in the WHERE clause. The UI and the
agent never write SQL themselves, so they cannot forget this filter.

Only the tables needed so far are covered; later phases add more functions.
"""

import sqlite3

import bcrypt


# ---------- Companies and users ----------

def create_company(conn: sqlite3.Connection, name: str) -> int:
    """Insert a company and return its id."""
    cur = conn.execute("INSERT INTO companies (name) VALUES (?)", (name,))
    return cur.lastrowid


def create_user(conn: sqlite3.Connection, company_id: int, email: str, password: str,
                role: str = "analyst") -> int:
    """Insert a user with a bcrypt-hashed password. The plain password is never stored."""
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    cur = conn.execute(
        "INSERT INTO users (company_id, email, password_hash, role) VALUES (?, ?, ?, ?)",
        (company_id, email.strip().lower(), password_hash, role),
    )
    return cur.lastrowid


def authenticate(conn: sqlite3.Connection, email: str, password: str) -> sqlite3.Row | None:
    """Return the user row if email + password match, otherwise None."""
    row = conn.execute(
        "SELECT id, company_id, email, role, password_hash FROM users WHERE email = ?",
        (email.strip().lower(),),
    ).fetchone()
    if row and bcrypt.checkpw(password.encode(), row["password_hash"].encode()):
        return row
    return None


# ---------- Datasets ----------

def add_dataset(conn: sqlite3.Connection, company_id: int, name: str,
                original_path: str, uploaded_by: int | None = None) -> int:
    """Register an uploaded file and return the new dataset id."""
    cur = conn.execute(
        "INSERT INTO datasets (company_id, name, original_path, uploaded_by) VALUES (?, ?, ?, ?)",
        (company_id, name, original_path, uploaded_by),
    )
    return cur.lastrowid


def list_datasets(conn: sqlite3.Connection, company_id: int) -> list[sqlite3.Row]:
    """All datasets of ONE company, newest first."""
    return conn.execute(
        "SELECT * FROM datasets WHERE company_id = ? ORDER BY uploaded_at DESC, id DESC",
        (company_id,),
    ).fetchall()


def get_dataset(conn: sqlite3.Connection, company_id: int, dataset_id: int) -> sqlite3.Row | None:
    """One dataset, but only if it belongs to company_id. Otherwise None."""
    return conn.execute(
        "SELECT * FROM datasets WHERE id = ? AND company_id = ?",
        (dataset_id, company_id),
    ).fetchone()


# ---------- Audit log ----------

def log_action(conn: sqlite3.Connection, company_id: int, user_id: int | None,
               action: str, details: str = "") -> None:
    """Record who did what, for the Reports & History page."""
    conn.execute(
        "INSERT INTO audit_log (company_id, user_id, action, details) VALUES (?, ?, ?, ?)",
        (company_id, user_id, action, details),
    )


# ---------- Dataset files and versions ----------
# Versions are reached through their dataset, so every query joins datasets and
# checks company_id there.

def set_dataset_path(conn: sqlite3.Connection, company_id: int, dataset_id: int, path: str) -> None:
    conn.execute("UPDATE datasets SET original_path = ? WHERE id = ? AND company_id = ?",
                 (path, dataset_id, company_id))


def add_version(conn: sqlite3.Connection, company_id: int, dataset_id: int, path: str,
                column_mapping: str | None = None, parent_version: int | None = None) -> int:
    """Create the next version number for a dataset. Returns the new version number."""
    if get_dataset(conn, company_id, dataset_id) is None:
        raise PermissionError("Dataset not found for this company.")
    row = conn.execute("SELECT COALESCE(MAX(version), 0) + 1 AS v FROM dataset_versions WHERE dataset_id = ?",
                       (dataset_id,)).fetchone()
    version = row["v"]
    conn.execute(
        "INSERT INTO dataset_versions (dataset_id, version, path, column_mapping, parent_version) "
        "VALUES (?, ?, ?, ?, ?)",
        (dataset_id, version, path, column_mapping, parent_version),
    )
    return version


def list_versions(conn: sqlite3.Connection, company_id: int, dataset_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT v.* FROM dataset_versions v JOIN datasets d ON d.id = v.dataset_id "
        "WHERE v.dataset_id = ? AND d.company_id = ? ORDER BY v.version",
        (dataset_id, company_id),
    ).fetchall()


def get_version(conn: sqlite3.Connection, company_id: int, dataset_id: int,
                version: int | None = None) -> sqlite3.Row | None:
    """A specific version, or the latest one when version is None."""
    sql = ("SELECT v.* FROM dataset_versions v JOIN datasets d ON d.id = v.dataset_id "
           "WHERE v.dataset_id = ? AND d.company_id = ?")
    params: list = [dataset_id, company_id]
    if version is not None:
        sql += " AND v.version = ?"
        params.append(version)
    return conn.execute(sql + " ORDER BY v.version DESC LIMIT 1", params).fetchone()


def set_column_mapping(conn: sqlite3.Connection, company_id: int, version_id: int, mapping_json: str) -> None:
    conn.execute(
        "UPDATE dataset_versions SET column_mapping = ? WHERE id = ? AND dataset_id IN "
        "(SELECT id FROM datasets WHERE company_id = ?)",
        (mapping_json, version_id, company_id),
    )


# ---------- Quality reports and cleaning decisions ----------

def save_quality_report(conn: sqlite3.Connection, version_id: int, report_json: str) -> None:
    conn.execute("INSERT INTO quality_reports (version_id, report_json) VALUES (?, ?)",
                 (version_id, report_json))


def get_quality_report(conn: sqlite3.Connection, company_id: int, version_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT q.* FROM quality_reports q JOIN dataset_versions v ON v.id = q.version_id "
        "JOIN datasets d ON d.id = v.dataset_id WHERE q.version_id = ? AND d.company_id = ? "
        "ORDER BY q.id DESC LIMIT 1",
        (version_id, company_id),
    ).fetchone()


def record_cleaning_decision(conn: sqlite3.Connection, company_id: int, dataset_id: int, user_id: int | None,
                             op_type: str, params_json: str, status: str) -> None:
    """Store an approved/rejected/applied cleaning operation (the human-in-the-loop record)."""
    if get_dataset(conn, company_id, dataset_id) is None:
        raise PermissionError("Dataset not found for this company.")
    conn.execute(
        "INSERT INTO cleaning_operations (dataset_id, op_type, params, status, decided_by, decided_at) "
        "VALUES (?, ?, ?, ?, ?, datetime('now'))",
        (dataset_id, op_type, params_json, status, user_id),
    )


def list_cleaning_decisions(conn: sqlite3.Connection, company_id: int, dataset_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT c.* FROM cleaning_operations c JOIN datasets d ON d.id = c.dataset_id "
        "WHERE c.dataset_id = ? AND d.company_id = ? ORDER BY c.id DESC",
        (dataset_id, company_id),
    ).fetchall()


def list_audit_log(conn: sqlite3.Connection, company_id: int, limit: int = 200) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT a.*, u.email FROM audit_log a LEFT JOIN users u ON u.id = a.user_id "
        "WHERE a.company_id = ? ORDER BY a.id DESC LIMIT ?",
        (company_id, limit),
    ).fetchall()
