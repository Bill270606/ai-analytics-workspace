"""Reports & History: saved reports, past AI conversations, and every human decision.

Everything shown here is read through db.repositories with the user's company_id,
so one company never sees another company's reports or chats.
"""

import json

import pandas as pd
import streamlit as st

from db import repositories as repo
from db.connection import get_connection
from ui.state import company_id
from ui.theme import card, chat_bubble, page_header, user_bubble

page_header("Reports & History",
            "Saved reports, past conversations and every approval decision.",
            eyebrow="AI")

with get_connection() as conn:
    reports = repo.list_reports(conn, company_id())
    sessions = repo.list_chat_sessions(conn, company_id())
    plans = repo.list_plans(conn, company_id())
    audit = repo.list_audit_log(conn, company_id())

tab_reports, tab_chats, tab_log = st.tabs([f"Reports ({len(reports)})", f"Chat history ({len(sessions)})",
                                          "Approvals & activity"])

# ---------- saved reports ----------
with tab_reports:
    if not reports:
        st.info("No saved reports yet. Ask the AI Data Analyst to *create a business report*, "
                "approve it, then click **Save report**.", icon=":material/description:")
    else:
        labels = {r["id"]: f"#{r['id']} · {r['title']} · {r['created_at']} · {r['email'] or ''}" for r in reports}
        report_id = st.selectbox("Report", list(labels), format_func=labels.get)
        with get_connection() as conn:
            report = repo.get_report(conn, company_id(), report_id)
        with card(f"report_{report_id}"):
            st.markdown(report["content"])
        evidence = json.loads(report["evidence_json"] or "{}")
        with st.expander(f"Evidence behind this report ({len(evidence)} tool results)",
                         icon=":material/fact_check:"):
            for evidence_id, item in evidence.items():
                st.markdown(f"**[{evidence_id}]** `{item['tool']}` input `{item['input']}`")
                st.json(item["result"], expanded=False)
        st.download_button("Download as Markdown", report["content"], file_name=f"report_{report_id}.md",
                           mime="text/markdown", icon=":material/download:")

# ---------- past conversations ----------
with tab_chats:
    if not sessions:
        st.info("No conversations yet.", icon=":material/forum:")
    else:
        labels = {s["id"]: f"{s['created_at']} · {s['title']} · {s['messages']} messages · {s['email'] or ''}"
                  for s in sessions}
        session_id = st.selectbox("Conversation", list(labels), format_func=labels.get)
        with get_connection() as conn:
            messages = repo.list_chat_messages(conn, company_id(), session_id)
        for m in messages:
            if m["role"] == "user":
                user_bubble(m["content"], str(m["created_at"])[:16])
                continue
            with chat_bubble(m["role"], f"hist_{m['id']}"):
                st.markdown(m["content"])
                meta = json.loads(m["tool_calls"]) if m["tool_calls"] else None
                if meta:
                    check = meta.get("verification")
                    if check and check["unverified"]:
                        st.caption(f":orange[Unverified numbers: {', '.join(check['unverified'][:8])}]")
                    elif check and check["checked"]:
                        st.caption(f":green[All {check['checked']} numbers matched the tool results.]")
                    calls = ", ".join(f"{c['evidence_id'] or 'not run'} {c['tool']}" for c in meta["tool_calls"])
                    if calls:
                        st.caption(f"Engine: {meta['engine']} · Tools: {calls}")

# ---------- decisions and activity ----------
with tab_log:
    st.markdown("**Plan and report decisions**")
    if plans:
        rows = []
        for p in plans:
            plan = json.loads(p["steps_json"])
            rows.append({"When": p["created_at"], "Conversation": p["title"], "Type": plan["kind"],
                         "Decision": p["status"], "Steps": ", ".join(s["tool"] for s in plan["steps"]),
                         "Note": plan.get("note", "")})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.caption("No decisions yet.")
    st.markdown("**Activity log**")
    st.dataframe(pd.DataFrame([{"When": a["at"], "User": a["email"] or "—", "Action": a["action"],
                                "Details": a["details"]} for a in audit]),
                 hide_index=True, width="stretch")
