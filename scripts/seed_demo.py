"""Create a demo company with the sample data, ready to explore. Run from the project root:

    python scripts/seed_demo.py

It does nothing if the demo account already exists. The app also calls seed_demo()
on start when SEED_DEMO_DATA=true and the database has no companies yet.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import settings  # noqa: E402
from core.data import schema  # noqa: E402
from core.services import dataset_service as svc  # noqa: E402
from db import repositories as repo  # noqa: E402
from db.connection import get_connection, init_db  # noqa: E402


def seed_demo() -> bool:
    """Create the demo company, user and the two sample datasets. Returns False if it exists."""
    init_db()
    with get_connection() as conn:
        if conn.execute("SELECT 1 FROM users WHERE email = ?", (settings.DEMO_EMAIL,)).fetchone():
            return False
        cid = repo.create_company(conn, "Demo Retail Co")
        uid = repo.create_user(conn, cid, settings.DEMO_EMAIL, settings.DEMO_PASSWORD, role="admin")
        repo.log_action(conn, cid, None, "create_company", "Demo Retail Co (seeded)")
        for name in ("company_a_sales.csv", "company_b_sales.xlsx"):
            data = (ROOT / "sample_data" / name).read_bytes()
            ds = svc.upload_dataset(conn, cid, uid, name, data)
            raw = svc.load_dataframe(conn, cid, ds)
            svc.save_mapping(conn, cid, uid, ds, schema.suggest_mapping(list(raw.columns)))
    return True


def seed_if_empty() -> None:
    """Called by app.py: seed only when enabled and the database has no companies."""
    if not settings.SEED_DEMO_DATA:
        return
    init_db()
    with get_connection() as conn:
        empty = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0] == 0
    if empty:
        seed_demo()


if __name__ == "__main__":
    created = seed_demo()
    print(f"Demo company created. Sign in with {settings.DEMO_EMAIL} / {settings.DEMO_PASSWORD}"
          if created else "Demo account already exists; nothing changed.")
