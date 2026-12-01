"""Data Management page: upload files, pick the active dataset, map columns, see versions."""

import pandas as pd
import streamlit as st

from core.data.loader import DatasetValidationError
from core.data.schema import STANDARD_COLUMNS, suggest_mapping
from core.services import dataset_service as svc
from db import repositories as repo
from db.connection import get_connection
from ui.state import active_dataset_id, company_id, current_user, set_active_dataset
from ui.theme import card, kpi_card, page_header

NOT_MAPPED = "— not mapped —"

page_header("Data Management",
            "Upload CSV or Excel files, map their columns and manage versions.",
            eyebrow="Data")
cid, user_id = company_id(), current_user()["id"]

# ---------- Upload ----------
with card("upload"):
    st.subheader("Upload a dataset")
    uploaded = st.file_uploader("CSV or Excel (.xlsx)", type=["csv", "xlsx"])
    if uploaded is not None and st.button("Upload", type="primary", icon=":material/upload:"):
        try:
            with get_connection() as conn:
                new_id = svc.upload_dataset(conn, cid, user_id, uploaded.name, uploaded.getvalue())
            set_active_dataset(new_id)
            st.success(f"Uploaded **{uploaded.name}**. The original file is stored unchanged.")
        except DatasetValidationError as exc:
            st.error(str(exc))

# ---------- Dataset list ----------
with get_connection() as conn:
    datasets = repo.list_datasets(conn, cid)

if not datasets:
    st.info("No datasets yet. Try one of the files in the project's sample_data/ folder.")
    st.stop()

st.subheader("Your datasets")
names = {d["id"]: f"#{d['id']} · {d['name']}" for d in datasets}
ids = list(names)
current = active_dataset_id() if active_dataset_id() in names else ids[0]
chosen = st.selectbox("Active dataset (used by every page)", ids, index=ids.index(current),
                      format_func=names.get)
set_active_dataset(chosen)

with get_connection() as conn:
    versions = repo.list_versions(conn, cid, chosen)
    df = svc.load_dataframe(conn, cid, chosen)
    saved_mapping = svc.get_mapping(conn, cid, chosen)

col_a, col_b, col_c = st.columns(3)
kpi_card(col_a, "Rows", f"{len(df):,}", "table_rows")
kpi_card(col_b, "Columns", f"{len(df.columns)}", "view_column")
kpi_card(col_c, "Current version", f"v{versions[-1]['version']}", "history",
         note="original file kept unchanged")

tab_preview, tab_mapping, tab_versions = st.tabs(["Preview", "Column mapping", "Versions"])

with tab_preview:
    st.dataframe(df.head(200), width="stretch", hide_index=True)
    st.caption("First 200 rows of the current version.")

# ---------- Column mapping ----------
with tab_mapping:
    st.write("Tell the app what each of your columns means. Dashboards and the AI analyst "
             "use these standard names, so they work with any company's column names.")
    defaults = saved_mapping or suggest_mapping(list(df.columns))
    if not saved_mapping:
        st.caption("Suggested automatically from your column names. Check before saving.")
    options = [NOT_MAPPED] + list(df.columns)
    with st.form("mapping"):
        new_mapping = {}
        cols = st.columns(2)
        for i, (std, spec) in enumerate(STANDARD_COLUMNS.items()):
            label = f"{spec['label']}{' *' if spec['required'] else ''}"
            default = defaults.get(std)
            choice = cols[i % 2].selectbox(label, options,
                                           index=options.index(default) if default in options else 0,
                                           key=f"map_{chosen}_{std}")
            new_mapping[std] = "" if choice == NOT_MAPPED else choice
        st.caption("* required. Profit is calculated as revenue − cost when it is not mapped.")
        if st.form_submit_button("Save mapping", type="primary"):
            with get_connection() as conn:
                errors = svc.save_mapping(conn, cid, user_id, chosen, new_mapping)
            if errors:
                for e in errors:
                    st.error(e)
            else:
                st.success("Mapping saved.")

# ---------- Versions ----------
with tab_versions:
    st.dataframe(
        pd.DataFrame([{"Version": f"v{v['version']}",
                       "Based on": f"v{v['parent_version']}" if v["parent_version"] else "original upload",
                       "Created": v["created_at"],
                       "File": v["path"].split("/")[-1]} for v in versions]),
        width="stretch", hide_index=True,
    )
    st.caption("v1 is your original file and is never modified. Cleaning creates a new version.")
