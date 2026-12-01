"""Data Quality page: quality report + cleaning operations that the user approves."""

import pandas as pd
import streamlit as st

from core.data import cleaning
from core.services import dataset_service as svc
from db import repositories as repo
from db.connection import get_connection
from ui.state import company_id, current_user, require_active_dataset
from ui.theme import kpi_card, page_header

page_header("Data Quality",
            "Review problems in your data and approve the fixes you want.",
            eyebrow="Data")
cid, user_id = company_id(), current_user()["id"]
dataset_id = require_active_dataset()

with get_connection() as conn:
    report = svc.get_quality_report(conn, cid, dataset_id)
    proposals = svc.propose_cleaning(conn, cid, dataset_id)
    version = repo.get_version(conn, cid, dataset_id)["version"]
    history = repo.list_cleaning_decisions(conn, cid, dataset_id)

st.caption(f"Dataset #{dataset_id}, version v{version}")

# ---------- Summary ----------
m1, m2, m3, m4, m5 = st.columns(5)
score = report["quality_score"]
# A label goes with the color, so the meaning never depends on color alone.
status = ("Good", "up") if score >= 90 else ("Needs attention", "down") if score < 70 else ("Fair", "")
kpi_card(m1, "Quality score", f"{score}/100", "health_and_safety", note=status[0], trend=status[1])
kpi_card(m2, "Rows", f"{report['rows']:,}", "table_rows")
kpi_card(m3, "Duplicate rows", f"{report['duplicate_rows']:,}", "content_copy")
kpi_card(m4, "Missing cells", f"{report['missing_cells']:,}", "check_box_outline_blank")
kpi_card(m5, "Invalid values", f"{report['invalid_cells']:,}", "error")

for issue in report.get("business_issues", []):
    st.warning(issue["message"], icon=":material/warning:")
if "business_issues" not in report:
    st.caption("Map your columns on the Data Management page to also check business rules "
               "(negative revenue, future dates).")

# ---------- Column details ----------
st.subheader("Columns")
st.dataframe(
    pd.DataFrame([{
        "Column": c["name"], "Detected type": c["inferred_type"], "Missing": c["missing"],
        "Missing %": c["missing_pct"], "Invalid": c["invalid"],
        "Invalid examples": ", ".join(c["invalid_examples"]), "Unique values": c["unique"],
        "Extra spaces": "yes" if c["has_extra_spaces"] else "",
    } for c in report["column_profiles"]]),
    width="stretch", hide_index=True,
)

# ---------- Cleaning with approval ----------
st.subheader("Suggested cleaning")
if not proposals:
    st.success("No cleaning needed for this version.")
else:
    st.write("Nothing changes until you approve. Approved steps run **in the order shown** and "
             "create a new version; the current version and the original file stay as they are.")
    st.caption("Some suggestions are alternatives (e.g. fill missing values *or* remove those rows). "
               "Pick one per column.")
    table = pd.DataFrame([{"Approve": False, "Operation": op.description,
                           "Rows affected": op.affected_rows} for op in proposals])
    edited = st.data_editor(
        table, hide_index=True, width="stretch", key=f"ops_{dataset_id}_{version}",
        disabled=["Operation", "Rows affected"],
        column_config={"Approve": st.column_config.CheckboxColumn(width="small")},
    )
    approved = [op for op, ok in zip(proposals, edited["Approve"]) if ok]
    rejected = [op for op, ok in zip(proposals, edited["Approve"]) if not ok]
    both = cleaning.conflicting_choices(approved)
    if both:
        st.warning(f"You picked both *fill* and *remove* for: {', '.join(both)}. Filling runs first, "
                   "so no rows will be removed. Untick one of them.", icon=":material/warning:")

    @st.dialog("Apply cleaning?")
    def confirm() -> None:
        st.write(f"These {len(approved)} operations will create version v{version + 1}:")
        for op in approved:
            st.markdown(f"- {op.description}")
        st.caption(f"The other {len(rejected)} suggestions will be recorded as rejected.")
        if st.button("Apply", type="primary"):
            with get_connection() as conn:
                new_version = svc.apply_cleaning(conn, cid, user_id, dataset_id, approved, rejected)
            st.session_state["cleaning_done"] = new_version
            st.rerun()

    if st.button(f"Review and apply {len(approved)} approved", type="primary",
                 disabled=not approved, icon=":material/rule:"):
        confirm()

if "cleaning_done" in st.session_state:
    st.success(f"Created version v{st.session_state.pop('cleaning_done')}. The report above is for the new version.")

# ---------- Decision history ----------
if history:
    st.subheader("Decision history")
    st.dataframe(pd.DataFrame([{"When": h["decided_at"], "Operation": h["op_type"],
                                "Parameters": h["params"], "Decision": h["status"]} for h in history]),
                 width="stretch", hide_index=True)
