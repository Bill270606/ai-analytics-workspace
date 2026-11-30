"""AI Data Analyst: a chat about the active dataset.

The page only displays things. All work happens in agent.service.ask(), which runs
the same analysis tools as the dashboard and tags every result with an evidence id.
"""

import streamlit as st

from agent import agent_engine
from agent.client import AgentError
from agent.service import ask
from agent.tools.base import ToolContext
from core.visualization import charts
from ui.components.dashboard import load_standard_data
from ui.state import company_id
from ui.theme import page_header

EXAMPLES = [
    "Why did revenue decrease last month?",
    "Which products have the lowest profit margin?",
    "Which region performs best?",
    "Who are our most valuable customers?",
    "What business risks can you identify?",
    "Recommend strategies to increase revenue.",
]

page_header("AI Data Analyst", "Ask business questions about your active dataset in natural language.")
data = load_standard_data()
dataset_id = st.session_state["active_dataset_id"]

# One conversation per dataset, kept for this browser session.
key = f"chat_{company_id()}_{dataset_id}"
if key not in st.session_state:
    st.session_state[key] = {
        "messages": [],    # what the page shows: {"role", "content", "tool_calls", "charts"}
        "history": [],     # what Claude sees (API format)
        "ctx": ToolContext(data=data, company_id=company_id(), dataset_id=dataset_id),
    }
chat = st.session_state[key]
chat["ctx"].data = data  # always use the latest cleaned version

engine = agent_engine()
top = st.columns([3, 1])
if engine == "claude":
    top[0].success("Engine: **Claude** (tool calling).", icon=":material/smart_toy:")
else:
    top[0].info("Engine: **Demo mode** (no API key). Tools are picked by keyword rules; "
                "numbers are real. Add `ANTHROPIC_API_KEY` to `.env` to use Claude.",
                icon=":material/science:")
if top[1].button("New conversation", icon=":material/restart_alt:", width="stretch"):
    del st.session_state[key]
    st.rerun()


def show_details(message: dict, n: int) -> None:
    """Charts, then a collapsed list of the tools that produced the evidence."""
    for i, spec in enumerate(message.get("charts", [])):
        st.caption(spec.get("title", "").replace("_", " ").capitalize())
        st.plotly_chart(charts.chart_from_spec(spec), width="stretch",
                        key=f"{key}_chart_{n}_{i}")
    calls = message.get("tool_calls", [])
    if calls:
        with st.expander(f"Evidence: {len(calls)} tool call(s)", icon=":material/fact_check:"):
            for call in calls:
                status = f"**[{call.evidence_id}]**" if call.evidence_id else ":red[failed]"
                st.markdown(f"{status} `{call.name}` input `{call.input}`"
                            + (f"  \n:red[{call.error}]" if call.error else ""))


# Conversation so far.
if not chat["messages"]:
    st.markdown("**Try one of these questions:**")
    cols = st.columns(3)
    for i, example in enumerate(EXAMPLES):
        if cols[i % 3].button(example, key=f"example_{i}", width="stretch"):
            st.session_state["pending_question"] = example
            st.rerun()

for n, message in enumerate(chat["messages"]):
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message["role"] == "assistant":
            show_details(message, n)

question = st.chat_input("Ask about revenue, profit, customers, products, risks...")
question = question or st.session_state.pop("pending_question", None)

if question:
    chat["messages"].append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        try:
            with st.spinner("Analyzing your data..."):
                result = ask(question, chat["history"], chat["ctx"])
            reply = {"role": "assistant", "content": result.answer,
                     "tool_calls": result.tool_calls, "charts": result.charts}
        except AgentError as exc:
            reply = {"role": "assistant", "content": f":red[{exc}]", "tool_calls": [], "charts": []}
        chat["messages"].append(reply)
        st.markdown(reply["content"])
        show_details(reply, len(chat["messages"]) - 1)
