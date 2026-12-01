"""Phase 9: end-to-end tests with the two sample companies.

Each test walks the same path a user does in the app, through the same service
functions the pages call:

    sign up -> upload -> quality report -> map columns -> approve cleaning
    -> dashboard KPIs -> ask the AI analyst -> approve + save a report -> history

Company A: English CSV with deliberate errors (duplicates, bad numbers/dates, negatives).
Company B: Excel file with Vietnamese column names and NO cost column (no profit).
"""

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from agent.service import ask, resume
from agent.tools.base import ToolContext
from config import settings
from core.analytics.kpis import compute_kpis
from core.analytics.revenue import revenue_by
from core.data import schema
from core.data.loader import DatasetValidationError
from core.services import chat_service
from core.services import dataset_service as svc
from db import repositories as repo
from db.connection import get_connection, init_db

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "sample_data"
QUESTIONS = [
    "Why did revenue decrease last month?",
    "Which products have the lowest profit margin?",
    "Who are our most valuable customers?",
    "Which region performs best?",
    "What business risks can you identify?",
    "Recommend strategies to increase revenue.",
    "Tại sao doanh thu giảm?",
    "Khách hàng nào giá trị nhất?",
]


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """A fresh database and storage folder, with the free Demo engine."""
    monkeypatch.setattr(settings, "BASE_DIR", tmp_path)
    monkeypatch.setattr(settings, "COMPANIES_DIR", tmp_path / "storage" / "companies")
    monkeypatch.setattr(settings, "DATABASE_PATH", tmp_path / "app.db")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    init_db()
    return tmp_path


def onboard(file_name: str, company: str, email: str) -> dict:
    """Create a company, upload its file, save the suggested mapping, approve the fixes."""
    with get_connection() as conn:
        cid = repo.create_company(conn, company)
        uid = repo.create_user(conn, cid, email, "password123")
        data = (SAMPLES / file_name).read_bytes()
        ds = svc.upload_dataset(conn, cid, uid, file_name, data)
        raw = svc.load_dataframe(conn, cid, ds)
        mapping = schema.suggest_mapping(list(raw.columns))
        assert svc.save_mapping(conn, cid, uid, ds, mapping) == []
        # Approve every suggestion except filling money columns (that would invent revenue).
        proposals = svc.propose_cleaning(conn, cid, ds)
        approved = [op for op in proposals
                    if not (op.op_type == "fill_missing" and op.params.get("strategy") == "median")]
        rejected = [op for op in proposals if op not in approved]
        if approved:
            svc.apply_cleaning(conn, cid, uid, ds, approved, rejected)
        df = svc.load_standard_dataframe(conn, cid, ds)
    return {"company_id": cid, "user_id": uid, "dataset_id": ds, "data": df, "mapping": mapping,
            "original": data}


# ---------- company A: English CSV with errors ----------

def test_company_a_full_journey(workspace):
    a = onboard("company_a_sales.csv", "Company A", "a@demo.test")
    cid, ds, df = a["company_id"], a["dataset_id"], a["data"]

    # Original file is untouched and read-only; cleaning made a new version.
    with get_connection() as conn:
        original = settings.BASE_DIR / repo.get_dataset(conn, cid, ds)["original_path"]
        versions = [v["version"] for v in repo.list_versions(conn, cid, ds)]
        report = svc.get_quality_report(conn, cid, ds)
    assert original.read_bytes() == a["original"]
    assert not original.stat().st_mode & 0o222  # no write permission bits (root ignores them, so check bits)
    assert versions == [1, 2]
    assert report["duplicate_rows"] == 0

    # Clean data: no duplicates, no negative quantities, no missing revenue or dates.
    assert not df.duplicated().any()
    assert (df["quantity"] >= 0).all()
    assert df["revenue"].notna().all() and df["order_date"].notna().all()

    # Dashboard numbers are consistent with each other.
    k = compute_kpis(df)
    assert k["total_orders"] == df["order_id"].nunique()
    assert k["total_profit"] == pytest.approx(k["total_revenue"] - df["cost"].sum())
    assert revenue_by(df, "region")["revenue"].sum() == pytest.approx(k["total_revenue"])

    # Every demo answer cites evidence, and every number in it matches a tool result.
    ctx = ToolContext(data=df, company_id=cid, dataset_id=ds)
    for question in QUESTIONS:
        result = ask(question, [], ctx)
        assert "[E" in result.answer, question
        assert result.verification.ok, (question, result.verification)
        assert not any(c.error for c in result.tool_calls), question

    # The agent's revenue total equals the dashboard's.
    out = ask("Which region performs best?", [], ctx)
    evidence = ctx.evidence[out.tool_calls[0].evidence_id]["result"]
    assert evidence["total_revenue"] == pytest.approx(k["total_revenue"], abs=0.01)


def test_company_a_report_approval_and_history(workspace):
    a = onboard("company_a_sales.csv", "Company A", "a@demo.test")
    cid, uid, ds = a["company_id"], a["user_id"], a["dataset_id"]
    ctx = ToolContext(data=a["data"], company_id=cid, dataset_id=ds)
    with get_connection() as conn:
        sid = chat_service.start_session(conn, cid, uid, ds, "Create a business report")
        paused = ask("Create a business report", [], ctx)
        assert paused.pending.kind == "report" and ctx.evidence == {}  # nothing ran before approval
        chat_service.record_plan_decision(conn, cid, uid, sid, paused.pending, approved=True)
        result = resume(paused.pending, [], ctx, approved=True)
        chat_service.save_answer(conn, cid, sid, result)
        report_id = chat_service.save_report(conn, cid, uid, "Monthly review", result.answer, ctx,
                                             [c.evidence_id for c in result.tool_calls])
        saved = repo.get_report(conn, cid, report_id)
    assert result.verification.ok
    assert "Monthly review" == saved["title"] and "### Revenue by region" in saved["content"]


# ---------- company B: Vietnamese Excel without cost ----------

def test_company_b_vietnamese_excel_without_cost(workspace):
    b = onboard("company_b_sales.xlsx", "Công ty B", "b@demo.test")
    df = b["data"]
    # Vietnamese headers were recognised automatically.
    assert b["mapping"]["revenue"] == "Doanh thu" and b["mapping"]["order_date"] == "Ngày đặt hàng"
    assert "cost" not in b["mapping"] and "profit" not in df.columns
    assert len(df) == 800

    k = compute_kpis(df)
    assert k["total_profit"] is None and k["total_revenue"] > 0

    # Profit questions are answered honestly with revenue instead of failing or inventing profit.
    ctx = ToolContext(data=df, company_id=b["company_id"], dataset_id=b["dataset_id"])
    for question in QUESTIONS:
        result = ask(question, [], ctx)
        assert result.verification.ok, (question, result.verification)
        assert not any(c.error for c in result.tool_calls), question
    margin = ask("Which products have the lowest profit margin?", [], ctx)
    assert "no cost or profit column" in margin.answer


# ---------- isolation between the two companies ----------

def test_companies_cannot_see_each_other(workspace):
    a = onboard("company_a_sales.csv", "Company A", "a@demo.test")
    b = onboard("company_b_sales.xlsx", "Company B", "b@demo.test")
    with get_connection() as conn:
        assert [d["id"] for d in repo.list_datasets(conn, b["company_id"])] == [b["dataset_id"]]
        assert repo.get_dataset(conn, b["company_id"], a["dataset_id"]) is None
        with pytest.raises(PermissionError):
            svc.load_dataframe(conn, b["company_id"], a["dataset_id"])
        with pytest.raises(PermissionError):
            repo.add_version(conn, b["company_id"], a["dataset_id"], "x.parquet")
        # Files live in separate company folders.
        path_a = repo.get_dataset(conn, a["company_id"], a["dataset_id"])["original_path"]
        path_b = repo.get_dataset(conn, b["company_id"], b["dataset_id"])["original_path"]
    assert f"companies/{a['company_id']}/" in path_a and f"companies/{b['company_id']}/" in path_b


# ---------- bad files are refused before anything is stored ----------

@pytest.mark.parametrize("name, content, words", [
    ("empty.csv", b"", "empty"),
    ("virus.exe", b"MZ....", "type"),
    ("only_header.csv", b"a,b,c\n", "no data"),
    ("dup.csv", b"a,a,b\n1,2,3\n", "same name"),
    ("broken.xlsx", b"not really excel", "read"),
])
def test_bad_uploads_are_rejected(workspace, name, content, words):
    with get_connection() as conn:
        cid = repo.create_company(conn, "C")
        with pytest.raises(DatasetValidationError, match=f"(?i){words}"):
            svc.upload_dataset(conn, cid, None, name, content)
        assert repo.list_datasets(conn, cid) == []


def test_too_large_upload_is_rejected(workspace, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 0.001)
    with get_connection() as conn:
        cid = repo.create_company(conn, "C")
        with pytest.raises(DatasetValidationError, match="(?i)too large|MB"):
            svc.upload_dataset(conn, cid, None, "big.csv", b"a,b\n" + b"1,2\n" * 2000)


def test_mapping_with_missing_required_columns_is_refused(workspace):
    with get_connection() as conn:
        cid = repo.create_company(conn, "C")
        ds = svc.upload_dataset(conn, cid, None, "x.csv", b"name,city\nAn,Hue\nBinh,Hanoi\n")
        errors = svc.save_mapping(conn, cid, None, ds, schema.suggest_mapping(["name", "city"]))
        assert errors
        with pytest.raises(ValueError, match="Map the columns"):
            svc.load_standard_dataframe(conn, cid, ds)


# ---------- every page opens without an error ----------

PAGES = ["overview", "business_analytics", "data_management", "data_quality", "ai_analyst", "reports_history",
         "company_research"]


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_for_a_signed_in_user(workspace, page):
    a = onboard("company_a_sales.csv", "Company A", "a@demo.test")
    app = AppTest.from_file(str(ROOT / "ui" / "pages" / f"{page}.py"), default_timeout=60)
    app.session_state["user"] = {"id": a["user_id"], "company_id": a["company_id"],
                                 "company_name": "Company A", "email": "a@demo.test", "role": "admin"}
    app.session_state["active_dataset_id"] = a["dataset_id"]
    app.run()
    assert not app.exception, [e.value for e in app.exception]


def test_ai_page_answers_an_example_question(workspace):
    a = onboard("company_a_sales.csv", "Company A", "a@demo.test")
    app = AppTest.from_file(str(ROOT / "ui" / "pages" / "ai_analyst.py"), default_timeout=60)
    app.session_state["user"] = {"id": a["user_id"], "company_id": a["company_id"],
                                 "company_name": "Company A", "email": "a@demo.test", "role": "admin"}
    app.session_state["active_dataset_id"] = a["dataset_id"]
    app.run()
    app.chat_input[0].set_value("Which region performs best?").run()
    assert not app.exception
    text = " ".join(m.value for m in app.markdown)
    assert "[E1]" in text
    with get_connection() as conn:
        sessions = repo.list_chat_sessions(conn, a["company_id"])
    assert len(sessions) == 1 and sessions[0]["messages"] == 2


def test_login_page_shows_when_signed_out(workspace):
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    app.run()
    assert not app.exception
    assert any("Sign in" in t.label for t in app.tabs)


def test_ai_page_follow_up_chips_and_chart_card(workspace):
    """An answer with a chart shows a chart card and follow-up chips that ask the next question."""
    a = onboard("company_a_sales.csv", "Company A", "a@demo.test")
    app = AppTest.from_file(str(ROOT / "ui" / "pages" / "ai_analyst.py"), default_timeout=60)
    app.session_state["user"] = {"id": a["user_id"], "company_id": a["company_id"],
                                 "company_name": "Company A", "email": "a@demo.test", "role": "admin"}
    app.session_state["active_dataset_id"] = a["dataset_id"]
    app.run()
    app.chat_input[0].set_value("Which region performs best?").run()
    assert not app.exception
    assert any(t.label == "Table" for t in app.toggle)          # chart card controls
    chips = [b for b in app.button if b.label == "Break down revenue by product"]
    assert chips and not any(b.label == "Compare revenue by region" for b in app.button)  # already answered
    chips[0].click().run()
    assert not app.exception
    with get_connection() as conn:
        sessions = repo.list_chat_sessions(conn, a["company_id"])
    assert sessions[0]["messages"] == 4


def test_company_research_sample_company_and_analysis(workspace):
    """Works offline with the built-in sample: KPIs, charts, and an analysis whose numbers all check out."""
    a = onboard("company_a_sales.csv", "Company A", "a@demo.test")
    app = AppTest.from_file(str(ROOT / "ui" / "pages" / "company_research.py"), default_timeout=60)
    app.session_state["user"] = {"id": a["user_id"], "company_id": a["company_id"],
                                 "company_name": "Company A", "email": "a@demo.test", "role": "admin"}
    app.session_state["research_symbol"] = "DEMO"
    app.run()
    assert not app.exception
    assert any("Sample data" in i.value for i in app.info)
    [b for b in app.button if b.label == "Analyze DEMO"][0].click().run()
    assert not app.exception
    assert any("numbers match the evidence" in c.value for c in app.caption)
    with get_connection() as conn:
        actions = [r["action"] for r in repo.list_audit_log(conn, a["company_id"])]
    assert "company_research" in actions
