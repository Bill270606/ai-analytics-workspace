"""Check that the environment is ready. Run from the project root:

    python scripts/check_env.py

It prints the Python and library versions, whether an API key is set
(never the key itself), and creates the SQLite database.
"""

import importlib
import sys
from pathlib import Path

# Make "config" and "db" importable when running this file directly.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import settings  # noqa: E402
from db.connection import get_connection, init_db  # noqa: E402

LIBRARIES = ["streamlit", "pandas", "numpy", "plotly", "openpyxl", "anthropic", "dotenv", "bcrypt"]


def main() -> int:
    ok = True
    print(f"Python {sys.version.split()[0]}")
    if sys.version_info < (3, 11):
        print("  ERROR: Python 3.11 or newer is required.")
        ok = False

    for name in LIBRARIES:
        try:
            module = importlib.import_module(name)
            print(f"  [ok] {name} {getattr(module, '__version__', '')}")
        except ImportError:
            print(f"  [missing] {name}  ->  pip install -r requirements.txt")
            ok = False

    key_state = "set" if settings.has_anthropic_api_key() else "not set (needed from Phase 7)"
    print(f"ANTHROPIC_API_KEY: {key_state}")

    db_path = init_db()
    with get_connection() as conn:
        tables = [r["name"] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )]
    print(f"Database: {db_path} ({len(tables)} tables)")
    print("  " + ", ".join(tables))

    print("\nAll good." if ok else "\nFix the items above, then run this again.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
