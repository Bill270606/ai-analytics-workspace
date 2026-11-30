"""Dashboard building blocks: loading the standard data, the filter bar, number formats."""

from datetime import date

import pandas as pd
import streamlit as st

from core.analytics.filters import apply_filters, filter_options
from core.services import dataset_service as svc
from db.connection import get_connection
from ui.state import company_id, require_active_dataset


def load_standard_data() -> pd.DataFrame:
    """The active dataset with standard columns, or stop the page with a helpful hint."""
    dataset_id = require_active_dataset()
    try:
        with get_connection() as conn:
            return svc.load_standard_dataframe(conn, company_id(), dataset_id)
    except ValueError as exc:
        st.info(str(exc), icon=":material/table_chart:")
        st.stop()


def filter_bar(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """Date range + region + category filters in one row above the charts."""
    opts = filter_options(df)
    c1, c2, c3 = st.columns([1.2, 1, 1])
    start, end = opts["min_date"], opts["max_date"]
    if start and end:
        picked = c1.date_input("Date range", value=(start, end), min_value=start, max_value=end,
                               key=f"{key}_dates")
        # While the user is picking, Streamlit may return only the start date.
        if isinstance(picked, (tuple, list)) and len(picked) == 2:
            start, end = picked
    regions = c2.multiselect("Region", opts["regions"], placeholder="All regions", key=f"{key}_regions")
    categories = c3.multiselect("Category", opts["categories"], placeholder="All categories",
                                key=f"{key}_categories")
    filtered = apply_filters(df, start, end, regions, categories)
    if filtered.empty:
        st.warning("No rows match these filters.")
        st.stop()
    return filtered


def money(value: float | None) -> str:
    """1234567 -> '1.23M'. Short enough for KPI cards."""
    if value is None or pd.isna(value):
        return "—"
    for limit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= limit:
            return f"{value / limit:,.1f}{suffix}"
    return f"{value:,.2f}"


def pct(value: float | None) -> str:
    return "—" if value is None or pd.isna(value) else f"{value:+.1f}%"


def period_label(start: date, end: date) -> str:
    return f"{start:%d %b %Y} – {end:%d %b %Y}"
