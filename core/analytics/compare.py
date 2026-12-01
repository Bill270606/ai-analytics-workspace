"""Period comparison and small time series for the KPI strip.

compare_periods() answers "how does the selected period compare with the period
of the same length just before it?". kpi_series() gives the points of the small
trend lines (sparklines) drawn under each KPI.
"""

from datetime import date, timedelta

import pandas as pd

from core.analytics.kpis import compute_kpis

# KPI name -> key in compute_kpis(). Growth is not compared: it already is a change.
METRICS = {
    "revenue": "total_revenue",
    "profit": "total_profit",
    "orders": "total_orders",
    "customers": "total_customers",
    "aov": "average_order_value",
}


def previous_window(start: date, end: date) -> tuple[date, date]:
    """The window of the same number of days that ends the day before `start`."""
    days = (end - start).days + 1
    return start - timedelta(days=days), start - timedelta(days=1)


def change_pct(current: float | None, previous: float | None) -> float | None:
    """Percent change, or None when it can't be computed honestly (missing or zero base)."""
    if current is None or previous is None or not previous:
        return None
    return 100 * (current - previous) / abs(previous)


def compare_periods(current: pd.DataFrame, previous: pd.DataFrame) -> dict:
    """{metric: {"current", "previous", "change_pct"}} for each KPI in METRICS.

    `previous` is usually the same filters applied to previous_window(). When it has
    no rows (the data starts inside the selected range), every change is None.
    """
    now = compute_kpis(current)
    before = compute_kpis(previous) if len(previous) else {}
    out = {}
    for name, key in METRICS.items():
        value, base = now.get(key), before.get(key)
        out[name] = {"current": value, "previous": base, "change_pct": change_pct(value, base)}
    return out


def series_frequency(df: pd.DataFrame) -> str:
    """Day, week or month points, so a sparkline has roughly 10 to 60 points."""
    dates = df["order_date"].dropna()
    days = (dates.max() - dates.min()).days if len(dates) else 0
    return "D" if days <= 45 else ("W" if days <= 200 else "M")


def kpi_series(df: pd.DataFrame, freq: str | None = None) -> pd.DataFrame:
    """One row per period: revenue, profit (if any), orders, customers (if any), aov."""
    if "order_date" not in df or df["order_date"].isna().all():
        return pd.DataFrame()
    freq = freq or series_frequency(df)
    data = df.dropna(subset=["order_date"]).copy()
    data["period"] = data["order_date"].dt.to_period(freq).dt.to_timestamp()
    agg = {"revenue": ("revenue", "sum")}
    if "profit" in data and data["profit"].notna().any():
        agg["profit"] = ("profit", "sum")
    has_orders = "order_id" in data and data["order_id"].notna().any()
    agg["orders"] = ("order_id", "nunique") if has_orders else ("revenue", "size")
    if "customer_id" in data and data["customer_id"].notna().any():
        agg["customers"] = ("customer_id", "nunique")
    out = data.groupby("period", as_index=False).agg(**agg).sort_values("period")
    out["aov"] = out["revenue"] / out["orders"].where(out["orders"] > 0)
    return out.reset_index(drop=True)


def complete_periods(series: pd.DataFrame, df: pd.DataFrame, freq: str) -> tuple[pd.DataFrame, bool]:
    """Drop a first or last period the data only partly covers (it would show a fake dip).

    Returns (series, trimmed) so the page can say that partial periods were left out.
    """
    if series.empty or freq == "D":
        return series, False
    dates = df["order_date"].dropna()
    first, last = dates.min().normalize(), dates.max().normalize()
    offset = {"M": pd.offsets.MonthEnd(0), "Q": pd.offsets.QuarterEnd(0)}.get(freq, pd.Timedelta(days=6))
    keep = pd.Series(True, index=series.index)
    if series["period"].iloc[0] < first:                     # data starts after the period starts
        keep.iloc[0] = False
    if series["period"].iloc[-1] + offset > last:            # data ends before the period ends
        keep.iloc[-1] = False
    trimmed = series[keep].reset_index(drop=True)
    # Keep the raw series when trimming would leave too little to draw.
    return (trimmed, True) if len(trimmed) >= 2 and not keep.all() else (series, False)
