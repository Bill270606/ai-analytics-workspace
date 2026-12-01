"""Customer segments (RFM) and the month x dimension revenue grid used by the 3D charts.

RFM = Recency (days since the last order), Frequency (number of orders) and
Monetary (total revenue). Each is scored 1-5 by rank among all customers, then a few
simple rules name the segment. Recency is counted from the LAST date in the data,
so an old file is judged by its own timeline, not by today's date.
"""

import numpy as np
import pandas as pd

from core.analytics import require

# Fixed order: also the color order in the 3D chart and the row order of the summary.
SEGMENTS = ["Champions", "Loyal", "New", "Potential", "At risk", "Hibernating"]
SEGMENT_HELP = {
    "Champions": "Bought recently, often, and spend the most.",
    "Loyal": "Buy often; worth rewarding.",
    "New": "First orders were recent; help them come back.",
    "Potential": "Average on every measure; could grow.",
    "At risk": "Used to buy often, but not lately.",
    "Hibernating": "Few orders and none recently.",
}


def _score(values: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """1-5 score from the rank (ties share a rank, so equal values get equal scores)."""
    pct = values.rank(method="average", pct=True, ascending=higher_is_better)
    return np.ceil(pct * 5).clip(1, 5).astype(int)


def segment(r: int, f: int, m: int) -> str:
    """Name a customer from their three 1-5 scores. First matching rule wins."""
    if r >= 4 and f >= 4 and m >= 4:
        return "Champions"
    if r <= 2 and f >= 3:
        return "At risk"
    if r <= 2:
        return "Hibernating"
    if f >= 4:
        return "Loyal"
    if r >= 4 and f <= 2:
        return "New"
    return "Potential"


def rfm_table(df: pd.DataFrame) -> pd.DataFrame:
    """One row per customer: recency_days, orders, revenue, r/f/m scores and segment."""
    require(df, "customer_id", "order_date", "revenue")
    data = df.dropna(subset=["customer_id", "order_date"])
    last_day = data["order_date"].max()
    has_orders = "order_id" in data and data["order_id"].notna().any()
    out = data.groupby("customer_id").agg(
        last_order=("order_date", "max"),
        orders=("order_id", "nunique") if has_orders else ("revenue", "size"),
        revenue=("revenue", "sum"),
    ).reset_index()
    out["recency_days"] = (last_day - out["last_order"]).dt.days
    out["r"] = _score(out["recency_days"], higher_is_better=False)   # fewer days = better
    out["f"] = _score(out["orders"])
    out["m"] = _score(out["revenue"])
    out["segment"] = [segment(r, f, m) for r, f, m in zip(out["r"], out["f"], out["m"])]
    return out.drop(columns="last_order").sort_values("revenue", ascending=False).reset_index(drop=True)


def segment_summary(rfm: pd.DataFrame) -> pd.DataFrame:
    """Customers, revenue and share of revenue per segment, in SEGMENTS order."""
    total = rfm["revenue"].sum()
    out = (rfm.groupby("segment").agg(customers=("customer_id", "size"), revenue=("revenue", "sum"),
                                      avg_orders=("orders", "mean"), avg_recency_days=("recency_days", "mean"))
           .reindex(SEGMENTS).dropna(subset=["customers"]).reset_index())
    out["customers"] = out["customers"].astype(int)
    out["share_pct"] = 100 * out["revenue"] / total if total else 0.0
    out["meaning"] = out["segment"].map(SEGMENT_HELP)
    return out


def revenue_grid(df: pd.DataFrame, dimension: str = "region") -> pd.DataFrame:
    """Revenue per month (rows) x dimension value (columns); months with no sales are 0."""
    require(df, "order_date", "revenue", dimension)
    data = df.dropna(subset=["order_date", dimension])
    month = data["order_date"].dt.to_period("M").dt.to_timestamp().rename("month")
    grid = data.groupby([month, data[dimension]])["revenue"].sum().unstack(fill_value=0.0)
    # Leave out a first or last month the data only partly covers (it would look like a dip).
    first, last = data["order_date"].min(), data["order_date"].max()
    keep = [m >= first.normalize() and m + pd.offsets.MonthEnd(0) <= last.normalize() for m in grid.index]
    if sum(keep) >= 2:
        grid = grid[keep]
    # Largest total first, so the biggest region sits at the front of the 3D view.
    return grid[grid.sum().sort_values(ascending=False).index]
