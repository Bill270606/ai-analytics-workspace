"""Shared look and feel: page config and a small amount of CSS for an enterprise style."""

import streamlit as st

from config.settings import APP_NAME


def apply_theme() -> None:
    """Configure the page and inject global CSS. Call once, at the top of app.py."""
    st.set_page_config(page_title=APP_NAME, page_icon=":material/insights:", layout="wide")
    st.markdown(
        """
        <style>
        .block-container {padding-top: 2rem; max-width: 1400px;}
        h1, h2, h3 {letter-spacing: -0.01em;}
        </style>
        """,
        unsafe_allow_html=True,
    )


def page_header(title: str, subtitle: str) -> None:
    """Render a consistent title + subtitle at the top of each page."""
    st.title(title)
    st.caption(subtitle)
