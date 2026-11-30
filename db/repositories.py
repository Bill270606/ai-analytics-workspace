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
