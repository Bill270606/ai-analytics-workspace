"""Dashboard building blocks: loading the standard data, the filter bar, number formats."""

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from core.analytics.compare import previous_window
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


# Period presets, counted back from the LAST date in the data (not today), so an
# older file still shows its own last 30/90 days.
PRESETS = {"30D": 30, "90D": 90, "12M": 365, "All": None, "Custom": "custom"}
PRESET_HELP = ("Last 30 days, 90 days or 12 months of your data (counted back from its last date), "
               "all of it, or a custom range.")


@dataclass
class Selection:
    """What the filter bar picked, plus the rows for it and for the period just before."""
    data: pd.DataFrame
    start: date | None
    end: date | None
    previous: pd.DataFrame | None   # None = no full earlier period to compare with
    previous_start: date | None
    previous_end: date | None
    label: str                      # e.g. "last 90 days"


def select_period(df: pd.DataFrame, key: str, export: bool = True) -> Selection:
    """Period presets + region + category filters (+ CSV export) in one row above the charts."""
    opts = filter_options(df)
    c1, c2, c3, c4 = st.columns([1.5, 1, 1, .42], vertical_alignment="bottom")
    first, last = opts["min_date"], opts["max_date"]
    start, end, label = first, last, "all time"
    if first and last:
        span = (last - first).days
        default = "90D" if span > 200 else "All"
        preset = c1.segmented_control("Period", list(PRESETS), default=default, key=f"{key}_preset",
                                      help=PRESET_HELP) or default
        days = PRESETS[preset]
        if days == "custom":
            picked = c1.date_input("Custom range", value=(first, last), min_value=first, max_value=last,
                                   key=f"{key}_dates", label_visibility="collapsed")
            # While the user is picking, Streamlit may return only the start date.
            if isinstance(picked, (tuple, list)) and len(picked) == 2:
                start, end = picked
            label = "selected range"
        elif days:
            start, end = max(first, last - timedelta(days=days - 1)), last
            label = {"30D": "last 30 days", "90D": "last 90 days", "12M": "last 12 months"}[preset]
    regions = c2.multiselect("Region", opts["regions"], placeholder="All regions", key=f"{key}_regions")
    categories = c3.multiselect("Category", opts["categories"], placeholder="All categories",
                                key=f"{key}_categories")
    filtered = apply_filters(df, start, end, regions, categories)
    if filtered.empty:
        st.warning("No rows match these filters.")
        st.stop()
    if export:
        c4.download_button("Export", filtered.to_csv(index=False).encode("utf-8"), file_name=f"{key}_data.csv",
                           mime="text/csv", icon=":material/download:", key=f"{key}_export", width="stretch",
                           help="Download the filtered rows as CSV")

    # The period just before, with the same filters. Compare only when the data fully covers it,
    # otherwise a half-empty earlier period would show a fake jump.
    previous = prev_start = prev_end = None
    if start and end and first:
        prev_start, prev_end = previous_window(start, end)
        if prev_start >= first:
            previous = apply_filters(df, prev_start, prev_end, regions, categories)
    return Selection(filtered, start, end, previous, prev_start, prev_end, label)


def filter_bar(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """The filtered rows only (pages that do not compare periods)."""
    return select_period(df, key).data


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
