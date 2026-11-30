"""Headline KPIs: revenue, profit, orders, customers, average order value, growth."""

import pandas as pd

from core.analytics import require
from core.analytics.trends import monthly_totals


def count_orders(df: pd.DataFrame) -> int:
    """Distinct order ids when mapped (one order can have many product lines), else rows."""
    if "order_id" in df and df["order_id"].notna().any():
        return int(df["order_id"].nunique())
    return int(len(df))


def compute_kpis(df: pd.DataFrame) -> dict:
    """All six dashboard KPIs. Values are None when the needed column is not available."""
    require(df, "revenue")
    revenue = float(df["revenue"].sum())
    orders = count_orders(df)
    has_profit = "profit" in df and df["profit"].notna().any()
    profit = float(df["profit"].sum()) if has_profit else None
    has_customers = "customer_id" in df and df["customer_id"].notna().any()

    return {
        "total_revenue": revenue,
        "total_profit": profit,
        "profit_margin_pct": (100 * profit / revenue) if profit is not None and revenue else None,
        "total_orders": orders,
        "total_customers": int(df["customer_id"].nunique()) if has_customers else None,
        "average_order_value": revenue / orders if orders else None,
        **revenue_growth(df),
    }


def revenue_growth(df: pd.DataFrame) -> dict:
    """Growth of the last COMPLETE month vs the month before.

    A month is complete when the data reaches its last day. Comparing a half month
    with a full month would show a fake drop, so a partial last month is skipped.
    """
    empty = {"revenue_growth_pct": None, "growth_period": None, "growth_note": None}
    if "order_date" not in df or df["order_date"].isna().all():
        return empty
    monthly = monthly_totals(df)
    last_day = df["order_date"].max()
    note = None
    if not monthly.empty and last_day < monthly["month"].iloc[-1] + pd.offsets.MonthEnd(0):
        monthly = monthly.iloc[:-1]
        note = f"{last_day:%b %Y} is incomplete (data ends {last_day:%d %b}) and is excluded."
    if len(monthly) < 2:
        return empty
    current, previous = monthly.iloc[-1], monthly.iloc[-2]
    if not previous["revenue"]:
        return empty
    return {
        "revenue_growth_pct": 100 * (current["revenue"] - previous["revenue"]) / previous["revenue"],
        "growth_period": f"{current['month']:%b %Y} vs {previous['month']:%b %Y}",
        "growth_note": note,
    }
