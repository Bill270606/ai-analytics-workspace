"""Login and company sign-up.

Each user belongs to exactly one company. After login we store the user's
company_id in the session, and every query uses it.
"""

import sqlite3

import streamlit as st

from config.settings import APP_NAME
from db import repositories as repo
from db.connection import get_connection


def login_page() -> None:
    """Shown instead of the app when nobody is logged in."""
    _, center, _ = st.columns([1, 1.2, 1])
    with center:
        st.title(APP_NAME)
        st.caption("Business analytics with an AI data analyst.")
        sign_in, sign_up = st.tabs(["Sign in", "Create company workspace"])

        with sign_in, st.form("sign_in"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in", type="primary", use_container_width=True):
                with get_connection() as conn:
                    user = repo.authenticate(conn, email, password)
                    if user is None:
                        st.error("Wrong email or password.")
                    else:
                        _start_session(conn, user)
                        repo.log_action(conn, user["company_id"], user["id"], "sign_in")
                        st.rerun()

        with sign_up, st.form("sign_up"):
            company = st.text_input("Company name")
            email = st.text_input("Admin email")
            password = st.text_input("Password (at least 8 characters)", type="password")
            if st.form_submit_button("Create workspace", use_container_width=True):
                if not company.strip() or "@" not in email or len(password) < 8:
                    st.error("Enter a company name, a valid email and a password of 8+ characters.")
                else:
                    try:
                        with get_connection() as conn:
                            cid = repo.create_company(conn, company.strip())
                            repo.create_user(conn, cid, email, password, role="admin")
                            repo.log_action(conn, cid, None, "create_company", company.strip())
                            _start_session(conn, repo.authenticate(conn, email, password))
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error("That company name or email is already registered.")


def _start_session(conn: sqlite3.Connection, user: sqlite3.Row) -> None:
    company = conn.execute("SELECT name FROM companies WHERE id = ?", (user["company_id"],)).fetchone()
    st.session_state.clear()  # never carry data from a previous user's session
    st.session_state["user"] = {
        "id": user["id"], "company_id": user["company_id"], "company_name": company["name"],
        "email": user["email"], "role": user["role"],
    }


def logout() -> None:
    st.session_state.clear()
    st.rerun()
