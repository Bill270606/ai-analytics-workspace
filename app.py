"""Entry point. Run with:  streamlit run app.py

app.py sets up the theme, the database and the sidebar navigation.
Nobody sees the app pages before signing in: without a user in the session,
only the login page is registered.
"""

import streamlit as st

from db.connection import init_db
from scripts.seed_demo import seed_if_empty
from ui.auth import login_page, logout
from ui.state import current_user
from ui.theme import apply_theme, sidebar_user

apply_theme()

# Create the database and tables on first run (no-op afterwards).
init_db()
# Optional demo data for hosted demos (SEED_DEMO_DATA=true). Cached so it runs once per server.
st.cache_resource(seed_if_empty)()

user = current_user()
if user is None:
    st.navigation([st.Page(login_page, title="Sign in", icon=":material/login:")]).run()
    st.stop()

# Pages grouped into sidebar sections. st.navigation builds the sidebar menu for us.
pages = {
    "Dashboard": [
        st.Page("ui/pages/overview.py", title="Overview", icon=":material/dashboard:", default=True),
        st.Page("ui/pages/business_analytics.py", title="Business Analytics", icon=":material/query_stats:"),
    ],
    "Data": [
        st.Page("ui/pages/data_management.py", title="Data Management", icon=":material/upload_file:"),
        st.Page("ui/pages/data_quality.py", title="Data Quality", icon=":material/fact_check:"),
    ],
    "AI": [
        st.Page("ui/pages/ai_analyst.py", title="AI Data Analyst", icon=":material/smart_toy:"),
        st.Page("ui/pages/company_research.py", title="Company Research", icon=":material/travel_explore:"),
        st.Page("ui/pages/reports_history.py", title="Reports & History", icon=":material/history:"),
    ],
}

st.logo("static/logo.svg", icon_image="static/logo_icon.svg", size="large")
with st.sidebar:
    sidebar_user(user["email"], user["email"], user["company_name"])
    if st.button("Sign out", icon=":material/logout:", width="stretch"):
        logout()

st.navigation(pages).run()
