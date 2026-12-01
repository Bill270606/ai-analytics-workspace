"""AI Data Analyst: a chat about the active dataset, with a human in the loop.

The page only displays things and collects decisions. The work happens in
agent.service (ask / resume), which runs the same analysis tools as the dashboard,
tags every result with an evidence id, and checks the numbers of each answer.

Human-in-the-loop:
- "Review plan first" shows the tool calls before they run: approve or reject.
- Generating a business report always waits for approval, and saving it is a
  separate, explicit click.
"""

import html
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from agent import agent_engine
from agent.client import AgentError
from agent.service import ask, resume
from agent.tools.base import ToolContext
from core.services import chat_service
from core.visualization import charts
from db.connection import get_connection
from ui.components.dashboard import load_standard_data, money
from ui.state import company_id, current_user
from ui.theme import card, chat_bubble, page_header, user_bubble

EXAMPLES = [
    "Why did revenue decrease last month?",
    "Which products have the lowest profit margin?",
    "Which region performs best?",
    "Who are our most valuable customers?",
    "What business risks can you identify?",
    "Create a business report",
]

# Plain-language names for the plan card.
STEP_LABELS = {
    "inspect_dataset": "Look at the dataset's columns and date range",
    "calculate_statistics": "Calculate statistics",
    "analyze_revenue": "Break down revenue",
    "analyze_profit": "Break down profit and margins",
    "analyze_customers": "Analyze customers",
    "analyze_products": "Rank products",
    "analyze_sales_trends": "Compare the last two complete months",
    "detect_anomalies": "Look for unusual periods",
    "generate_visualization": "Draw a chart",
    "generate_business_report": "Assemble a business report draft",
}

# Follow-up suggestions under the latest answer: (question, "already answered?" check).
# Each question is worded so Demo mode routes it to the right tools too.
FOLLOW_UPS = [
    ("Break down revenue by product",
     lambda calls: any(c.name == "analyze_products" or c.input.get("group_by") == "product" for c in calls)),
    ("Compare revenue by region", lambda calls: any(c.input.get("group_by") == "region" for c in calls)),
    ("Why did revenue change last month?", lambda calls: any(c.name == "analyze_sales_trends" for c in calls)),
    ("Who are our most valuable customers?", lambda calls: any(c.name == "analyze_customers" for c in calls)),
    ("Which products have the lowest profit margin?", lambda calls: any(c.name == "analyze_profit" for c in calls)),
    ("What risks do you see?", lambda calls: any(c.name == "detect_anomalies" for c in calls)),
]

page_header("AI Data Analyst",
            "Ask questions about your data in plain language. Every answer shows its evidence.",
            eyebrow="AI")
data = load_standard_data()
dataset_id = st.session_state["active_dataset_id"]
user = current_user()

# One conversation per dataset, kept for this browser session.
key = f"chat_{company_id()}_{dataset_id}"
if key not in st.session_state:
    st.session_state[key] = {
        "messages": [],     # what the page shows: {"role", "content", "result"}
        "history": [],      # what Claude sees (API format)
        "ctx": ToolContext(data=data, company_id=company_id(), dataset_id=dataset_id),
        "session_id": None,  # chat_sessions row, created with the first question
        "pending": None,     # PendingApproval while the agent waits for the user
    }
chat = st.session_state[key]
chat["ctx"].data = data  # always use the latest cleaned version

# ---------- top bar ----------
if agent_engine() == "claude":
    badge = '<span class="aw-badge">Claude</span>'
else:
    badge = ('<span class="aw-badge aw-badge-demo" title="No API key: tools are picked by keyword rules. '
             'The numbers are real. Add ANTHROPIC_API_KEY to .env to use Claude.">Demo mode</span>')
top = st.columns([3, 1.1, 1], vertical_alignment="center")
top[0].markdown(f'<span class="aw-status"><span class="aw-dot"></span>Your data, just a question away.'
                f'&nbsp;{badge}</span>', unsafe_allow_html=True)
review_plan = top[1].toggle("Review plan first", key="review_plan",
                            help="Show the analysis steps and wait for your approval before any tool runs.")
if top[2].button("New conversation", icon=":material/restart_alt:", width="stretch"):
    del st.session_state[key]
    st.rerun()


# ---------- helpers ----------

def now_label() -> str:
    """Current time in the visitor's time zone (from the browser), e.g. '14:05'."""
    try:
        zone = ZoneInfo(st.context.timezone or "UTC")
    except Exception:  # unknown or missing time zone name
        zone = ZoneInfo("UTC")
    return datetime.now(zone).strftime("%H:%M")


def add_reply(result=None, error: str | None = None) -> None:
    """Store the agent's final answer (or an error) on screen and in the database."""
    if error:
        chat["messages"].append({"role": "assistant", "content": f":red[{error}]", "result": None,
                                 "time": now_label()})
        return
    chat["messages"].append({"role": "assistant", "content": result.answer, "result": result,
                             "time": now_label()})
    with get_connection() as conn:
        chat_service.save_answer(conn, company_id(), chat["session_id"], result)


def handle(result) -> None:
    """Either pause for approval or show the final answer."""
    if result.pending is not None:
        chat["pending"] = result.pending
        if result.answer:  # Claude may explain its plan before the tool calls
            chat["messages"].append({"role": "assistant", "content": result.answer, "result": None,
                                     "time": now_label()})
    else:
        chat["pending"] = None
        add_reply(result)


def show_verification(result) -> None:
    check = result.verification
    if check is None or check.checked == 0 and not check.unknown_citations:
        return
    if check.ok:
        st.caption(f":green[:material/verified: All {check.checked} numbers in this answer match the tool results.]")
    else:
        problems = []
        if check.unverified:
            problems.append("numbers not found in any tool result: " + ", ".join(check.unverified[:8]))
        if check.unknown_citations:
            problems.append("citations that do not exist: " + ", ".join(check.unknown_citations))
        st.warning("Check before using this answer. " + "; ".join(problems) + ".", icon=":material/report:")


def show_report_save(result, n: int) -> None:
    """A report draft is only saved after the user clicks Save."""
    if not result.report_drafts:
        return
    message = chat["messages"][n]
    if message.get("saved_report_id"):
        st.success(f"Saved as report #{message['saved_report_id']}. See **Reports & History**.",
                   icon=":material/task_alt:")
        return
    with st.form(f"{key}_save_{n}", border=True):
        st.markdown("**Save this report?** It will be stored with the evidence behind its numbers.")
        title = st.text_input("Report title", value=result.report_drafts[0].get("title", "Business report"))
        if st.form_submit_button("Save report", icon=":material/save:", type="primary"):
            evidence_ids = [c.evidence_id for c in result.tool_calls if c.evidence_id]
            with get_connection() as conn:
                message["saved_report_id"] = chat_service.save_report(
                    conn, company_id(), user["id"], title, result.answer, chat["ctx"], evidence_ids)
            st.rerun()


def chart_headline(spec: dict, data: pd.DataFrame) -> tuple[str, str]:
    """A headline number for the chart card, computed from the chart's own data."""
    metric = spec.get("y_label", "")
    if data.empty or metric == "margin_pct":
        return "", ""
    show = (lambda v: f"{v:,.0f}") if metric == "orders" else money
    if spec.get("type") == "line":
        unit = {"day": "days", "week": "weeks", "month": "months", "quarter": "quarters", "year": "years"}.get(
            spec.get("x_label", ""), "periods")
        return show(data["y"].sum()), f"Total over {len(data)} {unit}"
    best = data.loc[data["y"].idxmax()]
    return show(best["y"]), f"Highest: {best['x']}"


def chart_card(spec: dict, n: int, i: int) -> None:
    """One chart inside an answer: title, headline number, download, chart or table."""
    data = pd.DataFrame(spec.get("data", []), columns=["x", "y"])
    title = spec.get("title", "").replace("_", " ").capitalize()
    value, note = chart_headline(spec, data)
    with st.container(border=True, key=f"chartcard_{key}_{n}_{i}"):
        head, tools = st.columns([4, 1.4], vertical_alignment="top")
        head.markdown(f'<div class="aw-chart-title">{html.escape(title)}</div>'
                      + (f'<div class="aw-chart-value">{html.escape(value)}</div>'
                         f'<div class="aw-chart-note">{html.escape(note)}</div>' if value else ""),
                      unsafe_allow_html=True)
        table = tools.toggle("Table", key=f"{key}_table_{n}_{i}", help="Show the numbers as a table")
        named = data.rename(columns={"x": spec.get("x_label", "x"), "y": spec.get("y_label", "value")})
        tools.download_button("CSV", named.to_csv(index=False), file_name=f"{spec.get('title', 'chart')}.csv",
                              mime="text/csv", icon=":material/download:", key=f"{key}_csv_{n}_{i}",
                              help="Download the chart data")
        if table:
            st.dataframe(named, hide_index=True, width="stretch")
        else:
            st.plotly_chart(charts.chart_from_spec(spec), width="stretch", key=f"{key}_chart_{n}_{i}",
                            config=charts.CONFIG)


def follow_ups(result, n: int) -> None:
    """Suggested next questions and an 'ask again' button under the latest answer."""
    calls = result.tool_calls if result is not None else []
    has_profit = "profit" in chat["ctx"].data.columns
    options = [q for q, done in FOLLOW_UPS
               if not done(calls) and (has_profit or "profit" not in q)][:3]
    last_question = next((m["content"] for m in reversed(chat["messages"][:n]) if m["role"] == "user"), None)
    with st.container(key=f"chips_{key}_{n}", horizontal=True):
        for j, question in enumerate(options):
            if st.button(question, key=f"{key}_chip_{n}_{j}"):
                st.session_state["pending_question"] = question
                st.rerun()
        if last_question and st.button("", icon=":material/refresh:", key=f"{key}_again_{n}",
                                       help="Ask the same question again"):
            st.session_state["pending_question"] = last_question
            st.rerun()


def show_details(result, n: int) -> None:
    """Number check, charts, evidence list and the report save form."""
    show_verification(result)
    for i, spec in enumerate(result.charts):
        chart_card(spec, n, i)
    if result.tool_calls:
        with st.expander(f"Evidence: {len(result.tool_calls)} tool call(s)", icon=":material/fact_check:"):
            for call in result.tool_calls:
                status = f"**[{call.evidence_id}]**" if call.evidence_id else ":red[not run]"
                st.markdown(f"{status} `{call.name}` input `{call.input}`"
                            + (f"  \n:red[{call.error}]" if call.error else ""))
    show_report_save(result, n)


def plan_card() -> None:
    """Show the waiting steps with Approve / Reject buttons."""
    pending = chat["pending"]
    with card("plan"):
        if pending.kind == "report":
            st.markdown("**:material/approval: Approval needed: the analyst wants to create a business report.**")
        else:
            st.markdown("**:material/checklist: Analysis plan.** Nothing has run yet. Approve to run these steps:")
        for i, step in enumerate(pending.steps, start=1):
            args = ", ".join(f"{k}={v}" for k, v in step.input.items()) or "no options"
            st.markdown(f"{i}. {STEP_LABELS.get(step.name, step.name)} (`{step.name}`: {args})")
        note = st.text_input("Note for the analyst (optional, used when rejecting)", key=f"{key}_note")
        c1, c2, _ = st.columns([1, 1, 3])
        approve = c1.button("Approve and run", type="primary", icon=":material/play_arrow:", width="stretch")
        reject = c2.button("Reject", icon=":material/block:", width="stretch")
    if approve or reject:
        with get_connection() as conn:
            chat_service.record_plan_decision(conn, company_id(), user["id"], chat["session_id"],
                                              pending, approved=bool(approve), note=note)
        try:
            with st.spinner("Running the approved steps..." if approve else "Telling the analyst..."):
                result = resume(pending, chat["history"], chat["ctx"], approved=bool(approve), note=note)
            handle(result)
        except AgentError as exc:
            chat["pending"] = None
            add_reply(error=str(exc))
        st.rerun()


# ---------- conversation ----------

if not chat["messages"]:
    st.markdown('<div class="aw-empty"><div class="aw-empty-icon"><span class="material-symbols-rounded">'
                'smart_toy</span></div><h3>Ask anything about your data</h3>'
                '<p>Revenue, profit, customers, products, risks. Every number comes from your dataset '
                'and links to its evidence.</p></div>', unsafe_allow_html=True)
    with st.container(key="chips_examples", horizontal=True, horizontal_alignment="center"):
        for i, example in enumerate(EXAMPLES):
            if st.button(example, key=f"example_{i}"):
                st.session_state["pending_question"] = example
                st.rerun()

last = len(chat["messages"]) - 1
for n, message in enumerate(chat["messages"]):
    if message["role"] == "user":
        user_bubble(message["content"], message.get("time", ""))
        continue
    with chat_bubble("assistant", f"{key}_{n}"):
        st.markdown(message["content"])
        if message.get("result") is not None:
            show_details(message["result"], n)
        if message.get("time"):
            st.caption(message["time"])
    if n == last and chat["pending"] is None:
        follow_ups(message.get("result"), n)

if chat["pending"] is not None:
    plan_card()

question = st.chat_input("Ask about revenue, profit, customers, products, risks...",
                         disabled=chat["pending"] is not None)
question = question or st.session_state.pop("pending_question", None)

if question and chat["pending"] is None:
    with get_connection() as conn:
        if chat["session_id"] is None:
            chat["session_id"] = chat_service.start_session(conn, company_id(), user["id"], dataset_id, question)
        chat_service.save_question(conn, company_id(), chat["session_id"], question)
    chat["messages"].append({"role": "user", "content": question, "time": now_label()})
    user_bubble(question, chat["messages"][-1]["time"])
    with chat_bubble("assistant", f"{key}_new_a"):
        try:
            with st.spinner("Planning..." if review_plan else "Analyzing your data..."):
                handle(ask(question, chat["history"], chat["ctx"], review_plan=review_plan))
        except AgentError as exc:
            add_reply(error=str(exc))
    st.rerun()
