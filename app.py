"""Entry point. Run with:  streamlit run app.py

app.py only sets up the theme and the sidebar navigation.
Each page lives in ui/pages/ and contains display code only.
"""

import streamlit as st

from config.settings import APP_NAME
from db.connection import init_db
from ui.theme import apply_theme

apply_theme()

# Create the database and tables on first run (no-op afterwards).
init_db()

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
        st.Page("ui/pages/reports_history.py", title="Reports & History", icon=":material/history:"),
    ],
}

with st.sidebar:
    st.markdown(f"### {APP_NAME}")

st.navigation(pages).run()
