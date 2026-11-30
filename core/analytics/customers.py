"""Customer analysis."""

import pandas as pd

from core.analytics import require
from core.analytics.kpis import count_orders


def top_customers(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Customers with the most revenue, their orders and share of total revenue."""
    require(df, "customer_id", "revenue")
    rows = []
    for customer, group in df.dropna(subset=["customer_id"]).groupby("customer_id"):
        rows.append({"customer_id": customer, "revenue": group["revenue"].sum(),
                     "orders": count_orders(group)})
    out = pd.DataFrame(rows).sort_values("revenue", ascending=False)
    out["share_pct"] = 100 * out["revenue"] / df["revenue"].sum()
    out["cumulative_share_pct"] = out["share_pct"].cumsum()
    return out.head(n).reset_index(drop=True)
