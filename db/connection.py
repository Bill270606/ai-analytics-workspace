"""Open SQLite connections and create the tables.

Usage:
    with get_connection() as conn:
        conn.execute("SELECT 1")
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from config import settings


def init_db(db_path: Path | None = None) -> Path:
    """Create the database file (if needed) and all tables from schema.sql.

    Safe to call many times: the schema uses CREATE TABLE IF NOT EXISTS.
    Returns the path of the database file.
    """
    db_path = Path(db_path or settings.DATABASE_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema_sql = settings.SCHEMA_PATH.read_text(encoding="utf-8")
    with sqlite3.connect(db_path) as conn:
        conn.executescript(schema_sql)
    return db_path


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a connection that commits on success and rolls back on error.

    - row_factory = sqlite3.Row lets us read columns by name: row["email"].
    - foreign_keys must be switched on for every new connection in SQLite.
    """
    conn = sqlite3.connect(Path(db_path or settings.DATABASE_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
