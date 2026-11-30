"""Small helpers for session state, shared by all pages.

st.session_state survives page switches and reruns for one browser session.
We keep only ids there; the data itself is always loaded through services,
which check company_id.
"""

import streamlit as st

from db import repositories as repo
from db.connection import get_connection


def current_user() -> dict | None:
    """The logged-in user as {'id', 'company_id', 'company_name', 'email', 'role'} or None."""
    return st.session_state.get("user")


def company_id() -> int:
    """company_id of the logged-in user. Pages only run after login, so this is always set."""
    return current_user()["company_id"]


def active_dataset_id() -> int | None:
    return st.session_state.get("active_dataset_id")


def set_active_dataset(dataset_id: int | None) -> None:
    st.session_state["active_dataset_id"] = dataset_id


def require_active_dataset() -> int:
    """Return the active dataset id, or show a hint and stop the page."""
    dataset_id = active_dataset_id()
    if dataset_id is not None:
        with get_connection() as conn:
            if repo.get_dataset(conn, company_id(), dataset_id) is not None:
                return dataset_id
    st.info("Upload or select a dataset on the **Data Management** page first.",
            icon=":material/upload_file:")
    st.stop()
