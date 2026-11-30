"""Phase 8 checks: plan approval, report approval and saving, number verification,
chat history storage, and company isolation of all of it."""

import json

import pytest

from agent.demo_agent import plan_tools, resume_demo_agent, run_demo_agent
from agent.runner import resume_agent, run_agent
from agent.service import ask, drop_unfinished_turn, resume
from agent.tools.base import ToolContext
from agent.verify import extract_numbers, verify_answer
from core.services import chat_service
from db import repositories as repo
from tests.test_agent import FakeClient, response, text, tool_use  # noqa: F401  (fixtures below)
from tests.test_agent import data  # noqa: F401  (pytest fixture)


@pytest.fixture
def ctx(data) -> ToolContext:  # noqa: F811
    return ToolContext(data=data, company_id=1, dataset_id=1)


# ---------- plan approval (Claude engine, fake client) ----------

def plan_then_answer():
    return FakeClient([
        response("tool_use", text("I will check regions."),
                 tool_use("t1", "analyze_revenue", {"group_by": "region"})),
        response("end_turn", text("North leads [E1].")),
    ])


def test_review_plan_pauses_before_any_tool_runs(ctx):
    client, history = plan_then_answer(), []
    result = run_agent("Best region?", history, ctx, client, review_plan=True)
    assert result.stop_reason == "needs_approval" and result.pending.kind == "plan"
    assert [s.name for s in result.pending.steps] == ["analyze_revenue"]
    assert ctx.evidence == {}            # nothing ran yet
    assert len(client.requests) == 1


def test_approved_plan_runs_and_finishes(ctx):
    client, history = plan_then_answer(), []
    paused = run_agent("Best region?", history, ctx, client, review_plan=True)
    result = resume_agent(paused.pending, history, ctx, client, approved=True)
    assert result.answer == "North leads [E1]." and result.tool_calls[0].evidence_id == "E1"
    sent = client.requests[1]["messages"][-1]["content"][0]
    assert sent["tool_use_id"] == "t1" and sent["is_error"] is False


def test_rejected_plan_is_reported_to_claude_as_error(ctx):
    client, history = plan_then_answer(), []
    paused = run_agent("Best region?", history, ctx, client, review_plan=True)
    resume_agent(paused.pending, history, ctx, client, approved=False, note="use category instead")
    sent = client.requests[1]["messages"][-1]["content"][0]
    assert sent["is_error"] is True and "rejected" in sent["content"] and "use category" in sent["content"]
    assert ctx.evidence == {}


def test_report_tool_always_needs_approval(ctx):
    client = FakeClient([
        response("tool_use", tool_use("r1", "generate_business_report", {"title": "Q4"})),
        response("end_turn", text("## Q4 report")),
    ])
    history = []
    paused = run_agent("Make a report", history, ctx, client)  # review_plan is off
    assert paused.pending.kind == "report"
    result = resume_agent(paused.pending, history, ctx, client, approved=True)
    assert result.report_drafts and result.report_drafts[0]["title"] == "Q4"


def test_new_question_while_paused_keeps_history_valid(ctx):
    client = FakeClient([
        response("tool_use", tool_use("t1", "inspect_dataset", {})),
        response("end_turn", text("Hi")),
    ])
    history = [{"role": "user", "content": "old"}, {"role": "assistant", "content": [text("ok")]}]
    run_agent("q1", history, ctx, client, review_plan=True)
    drop_unfinished_turn(history)
    assert len(history) == 2  # the paused question and its tool_use are gone


# ---------- plan approval (demo engine) ----------

def test_demo_review_plan_and_resume(ctx):
    paused = run_demo_agent("Which region performs best?", ctx, review_plan=True)
    assert paused.pending.kind == "plan" and ctx.evidence == {}
    assert [s.name for s in paused.pending.steps] == [n for n, _ in plan_tools("Which region performs best?")]
    done = resume_demo_agent(paused.pending, ctx, approved=True)
    assert "[E1]" in done.answer
    rejected = resume_demo_agent(run_demo_agent("best region", ctx, True).pending, ctx, approved=False, note="no")
    assert "rejected" in rejected.answer and all(c.evidence_id is None for c in rejected.tool_calls)


def test_demo_report_needs_approval_and_has_sections(ctx, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    paused = ask("Create a business report", [], ctx)
    assert paused.pending.kind == "report" and paused.verification is None
    result = resume(paused.pending, [], ctx, approved=True)
    assert "### Revenue by category" in result.answer and result.report_drafts
    assert result.verification.ok, result.verification


# ---------- number verification ----------

def test_numbers_are_extracted_and_skipped_correctly():
    shown = [s for s, _, _ in extract_numbers(
        "Revenue 1,530,714.32 [E1] rose +110.6% in 2026-10 (Oct 2026), top 5, 4K Monitor, CUST-287, 466K, margin 23.64%")]
    assert shown == ["1,530,714.32", "+110.6%", "466K", "23.64%"]


def test_verification_matches_rounding_and_flags_invented_numbers():
    evidence = {"E1": {"tool": "t", "input": {}, "result": {"total": 1530714.32, "growth": 110.62,
                                                            "rows": [{"change": -2192.86}]}}}
    good = verify_answer("Revenue 1,530,714.32 (1.53M), +110.6%, South fell 2,192.86 [E1].", evidence)
    assert good.ok and good.checked == 4
    bad = verify_answer("Revenue will reach 2,000,000 next year [E1] [E9].", evidence)
    assert bad.unverified == ["2,000,000"] and bad.unknown_citations == ["E9"] and not bad.ok


@pytest.mark.parametrize("question", [
    "Why did revenue decrease last month?", "Which products have the lowest profit margin?",
    "Who are our best customers?", "Which region performs best?", "What are the risks?",
    "Recommend strategies", "Any anomalies?", "Khách hàng nào giá trị nhất?", "hello",
])
def test_every_demo_answer_passes_the_number_check(ctx, question, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    result = ask(question, [], ctx)
    assert result.verification.checked > 0
    assert result.verification.ok, (question, result.verification)


def test_claude_answer_with_made_up_number_is_flagged(ctx):
    client = FakeClient([
        response("tool_use", tool_use("t1", "inspect_dataset", {})),
        response("end_turn", text("You will earn 9,999,999.99 next month [E1].")),
    ])
    result = ask("Forecast?", [], ctx, client)
    assert result.verification.unverified == ["9,999,999.99"]


# ---------- storage and company isolation ----------

@pytest.fixture
def two_companies(conn):
    a = repo.create_company(conn, "A")
    b = repo.create_company(conn, "B")
    ua = repo.create_user(conn, a, "a@x.test", "password123")
    ub = repo.create_user(conn, b, "b@x.test", "password123")
    return a, ua, b, ub


def test_chat_plan_and_report_storage(conn, ctx, two_companies, monkeypatch):
    a, ua, b, _ = two_companies
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    sid = chat_service.start_session(conn, a, ua, None, "Create a business report")
    chat_service.save_question(conn, a, sid, "Create a business report")
    paused = ask("Create a business report", [], ctx)
    chat_service.record_plan_decision(conn, a, ua, sid, paused.pending, approved=True)
    result = resume(paused.pending, [], ctx, approved=True)
    chat_service.save_answer(conn, a, sid, result)
    ids = [c.evidence_id for c in result.tool_calls]
    report_id = chat_service.save_report(conn, a, ua, "Q4", result.answer, ctx, ids)

    messages = repo.list_chat_messages(conn, a, sid)
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert json.loads(messages[1]["tool_calls"])["verification"]["unverified"] == []
    assert repo.list_plans(conn, a)[0]["status"] == "approved"
    saved = repo.get_report(conn, a, report_id)
    assert saved["title"] == "Q4" and set(json.loads(saved["evidence_json"])) == set(ids)
    actions = [row["action"] for row in repo.list_audit_log(conn, a)]
    assert "report_approved" in actions and "save_report" in actions

    # Company B sees none of it and cannot write into A's session.
    assert repo.list_reports(conn, b) == [] and repo.get_report(conn, b, report_id) is None
    assert repo.list_chat_sessions(conn, b) == [] and repo.list_chat_messages(conn, b, sid) == []
    assert repo.list_plans(conn, b) == []
    with pytest.raises(PermissionError):
        repo.add_chat_message(conn, b, sid, "user", "sneaky")
