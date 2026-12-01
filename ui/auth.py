"""Login and company sign-up.

Each user belongs to exactly one company. After login we store the user's
company_id in the session, and every query uses it.
"""

import sqlite3

import streamlit as st

from config import settings
from core.services import auth_service
from db import repositories as repo
from db.connection import get_connection


HERO = """
<div class="aw-hero">
  <div class="aw-hero-brand"><span class="aw-hero-mark"><span class="material-symbols-rounded">bar_chart</span></span> AI Analytics Workspace</div>
  <h1>Turn your sales data into decisions.</h1>
  <p>Upload a spreadsheet, clean it with one click, and ask an AI analyst questions
     in plain English or Vietnamese. Every number it gives you is checked against your data.</p>
  <ul>
    <li><span class="material-symbols-rounded">dashboard</span><div><b>Live dashboards</b><br>
        Revenue, profit, customers and products, filtered in seconds.</div></li>
    <li><span class="material-symbols-rounded">cleaning_services</span><div><b>Data quality you control</b><br>
        See every problem and approve each fix. Your original file never changes.</div></li>
    <li><span class="material-symbols-rounded">verified</span><div><b>An AI analyst with evidence</b><br>
        Answers cite the exact analysis behind them, and you approve reports before they are saved.</div></li>
  </ul>
  <div class="aw-hero-foot">Each company's data is kept separate and private.</div>
</div>
"""

LOGIN_CSS = """
<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {display: none;}
.block-container {max-width: 1180px; padding-top: 4rem;}
.aw-hero {background-color: #0f172a; color: #cbd5e1; border-radius: 16px; padding: 2.4rem 2.4rem 2rem;
          min-height: 560px; text-align: left;
          background-image: linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px),
                            linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px);
          background-size: 28px 28px;}
.aw-hero-mark {width: 2rem; height: 2rem; border-radius: 8px; background: #ffffff; color: #0f172a;
               display: inline-grid; place-items: center;}
.aw-hero-mark .material-symbols-rounded {font-size: 1.2rem; background: none !important; color: #0f172a !important;
                                         padding: 0 !important;}
.aw-hero-brand {display: flex; align-items: center; gap: .6rem; font-weight: 700; color: #fff;
                font-size: 1rem; margin-bottom: 2.2rem;}
.aw-hero h1 {color: #ffffff; font-size: 2.2rem; line-height: 1.12; letter-spacing: -.035em;
             font-weight: 650; margin: 0 0 .9rem; padding: 0;}
.aw-hero p {color: #b7c4d6; font-size: 1.02rem; line-height: 1.6; margin-bottom: 1.6rem;}
.aw-hero ul {list-style: none; padding: 0; margin: 0; display: grid; gap: 1.05rem;}
.aw-hero li {display: flex; gap: .85rem; align-items: flex-start; font-size: .93rem; line-height: 1.45;
             color: #b7c4d6;}
.aw-hero li b {color: #ffffff; font-weight: 600;}
.aw-hero li .material-symbols-rounded {font-family: 'Material Symbols Rounded'; font-size: 1.3rem;
             color: #e2e8f0; border: 1px solid rgba(255, 255, 255, .12); border-radius: 8px; padding: .4rem;
             line-height: 1; font-style: normal;}
.aw-hero-foot {margin-top: 2rem; padding-top: 1.1rem; border-top: 1px solid rgba(255, 255, 255, .1);
               font-size: .83rem; color: #93a3b8;}
.aw-login-title {font-size: 1.6rem; font-weight: 650; color: #0f172a; letter-spacing: -.03em; margin-top: .6rem;}
.aw-login-sub {color: #64748b; margin: .25rem 0 1.2rem;}
</style>
"""


def login_page() -> None:
    """Shown instead of the app when nobody is logged in: product panel + sign-in card."""
    st.markdown(LOGIN_CSS, unsafe_allow_html=True)
    hero, _, center = st.columns([1.15, 0.08, 1], vertical_alignment="center")
    hero.markdown(HERO, unsafe_allow_html=True)
    with center:
        st.markdown('<div class="aw-login-title">Welcome back</div>'
                    '<div class="aw-login-sub">Sign in to your company workspace, or create a new one.</div>',
                    unsafe_allow_html=True)
        sign_in, sign_up = st.tabs(["Sign in", "Create company workspace"])

        with sign_in, st.form("sign_in"):
            email = st.text_input("Email", placeholder="you@company.com")
            password = st.text_input("Password", type="password", placeholder="Your password")
            if st.form_submit_button("Sign in", type="primary", width="stretch"):
                wait = auth_service.seconds_locked(email)
                if wait:
                    st.error(f"Too many wrong passwords. Try again in {wait // 60 + 1} minute(s).")
                else:
                    with get_connection() as conn:
                        user = repo.authenticate(conn, email, password)
                        if user is None:
                            auth_service.record_failure(email)
                            st.error("Wrong email or password.")
                        else:
                            auth_service.record_success(email)
                            _start_session(conn, user)
                            repo.log_action(conn, user["company_id"], user["id"], "sign_in")
                            st.rerun()
        if settings.SEED_DEMO_DATA:
            sign_in.info(f"Demo account: **{settings.DEMO_EMAIL}** / **{settings.DEMO_PASSWORD}**. "
                         "Everyone using the demo shares this company, so do not upload real data to it.",
                         icon=":material/info:")

        with sign_up, st.form("sign_up"):
            company = st.text_input("Company name", placeholder="e.g. Saigon Retail Co")
            email = st.text_input("Admin email", placeholder="you@company.com")
            password = st.text_input("Password (at least 8 characters)", type="password")
            if st.form_submit_button("Create workspace", width="stretch"):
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
