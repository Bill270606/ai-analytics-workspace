"""Saving what happens in the AI Data Analyst: questions, answers, plan decisions, reports.

Every function takes company_id from the logged-in session. Each decision a human
makes (approve/reject a plan, save a report) is also written to the audit log.
"""

import json
import sqlite3

from agent.result import AgentResult, PendingApproval
from agent.tools.base import ToolContext
from db import repositories as repo


def start_session(conn: sqlite3.Connection, company_id: int, user_id: int, dataset_id: int,
                  first_question: str) -> int:
    return repo.create_chat_session(conn, company_id, user_id, dataset_id, first_question)


def save_question(conn: sqlite3.Connection, company_id: int, session_id: int, question: str) -> None:
    repo.add_chat_message(conn, company_id, session_id, "user", question)


def save_answer(conn: sqlite3.Connection, company_id: int, session_id: int, result: AgentResult) -> None:
    calls = [{"tool": c.name, "input": c.input, "evidence_id": c.evidence_id, "error": c.error}
             for c in result.tool_calls]
    check = result.verification
    meta = {"engine": result.engine, "stop_reason": result.stop_reason, "tool_calls": calls,
            "verification": None if check is None else {
                "checked": check.checked, "unverified": check.unverified,
                "unknown_citations": check.unknown_citations}}
    repo.add_chat_message(conn, company_id, session_id, "assistant", result.answer,
                          json.dumps(meta, ensure_ascii=False))


def record_plan_decision(conn: sqlite3.Connection, company_id: int, user_id: int, session_id: int,
                         pending: PendingApproval, approved: bool, note: str = "") -> None:
    steps = [{"tool": s.name, "input": s.input} for s in pending.steps]
    status = "approved" if approved else "rejected"
    repo.save_plan(conn, company_id, session_id, json.dumps({"kind": pending.kind, "steps": steps,
                                                             "note": note}, ensure_ascii=False), status)
    repo.log_action(conn, company_id, user_id, f"{pending.kind}_{status}",
                    ", ".join(s["tool"] for s in steps) + (f" | note: {note}" if note else ""))


def save_report(conn: sqlite3.Connection, company_id: int, user_id: int, title: str, content: str,
                ctx: ToolContext, evidence_ids: list[str]) -> int:
    """Save an approved report together with the tool results that back its numbers."""
    title = (title or "").strip() or "Business report"
    evidence = {e: ctx.evidence[e] for e in evidence_ids if e in ctx.evidence}
    report_id = repo.save_report(conn, company_id, user_id, title, content,
                                 json.dumps(evidence, ensure_ascii=False, default=str))
    repo.log_action(conn, company_id, user_id, "save_report", f"#{report_id} {title}")
    return report_id
