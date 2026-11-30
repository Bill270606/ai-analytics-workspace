"""Revenue and profit over time."""

import pandas as pd

from core.analytics import require


def monthly_totals(df: pd.DataFrame) -> pd.DataFrame:
    """One row per month: revenue, profit (if available), orders, margin, month-over-month growth."""
    require(df, "order_date", "revenue")
    data = df.dropna(subset=["order_date"]).copy()
    data["month"] = data["order_date"].dt.to_period("M").dt.to_timestamp()

    agg = {"revenue": ("revenue", "sum")}
    if "profit" in data and data["profit"].notna().any():
        agg["profit"] = ("profit", "sum")
    if "order_id" in data and data["order_id"].notna().any():
        agg["orders"] = ("order_id", "nunique")
    else:
        agg["orders"] = ("revenue", "size")

    out = data.groupby("month", as_index=False).agg(**agg).sort_values("month")
    if "profit" in out:
        out["margin_pct"] = 100 * out["profit"] / out["revenue"]
    out["revenue_growth_pct"] = out["revenue"].pct_change() * 100
    return out.reset_index(drop=True)


def revenue_over_time(df: pd.DataFrame, freq: str = "M") -> pd.DataFrame:
    """Revenue per period. freq: 'D' day, 'W' week, 'M' month, 'Q' quarter."""
    require(df, "order_date", "revenue")
    data = df.dropna(subset=["order_date"])
    periods = data["order_date"].dt.to_period(freq).dt.to_timestamp()
    return (data.groupby(periods)["revenue"].sum()
            .rename_axis("period").reset_index().sort_values("period"))
