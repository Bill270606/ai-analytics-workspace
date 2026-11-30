"""Revenue broken down by a dimension (region, category, product, customer)."""

import pandas as pd

from core.analytics import require

DIMENSIONS = ("region", "category", "product", "customer_id")


def revenue_by(df: pd.DataFrame, dimension: str) -> pd.DataFrame:
    """Revenue, share of total and orders per value of `dimension`, largest first."""
    if dimension not in DIMENSIONS:
        raise ValueError(f"dimension must be one of {DIMENSIONS}")
    require(df, dimension, "revenue")
    out = (df.groupby(dimension, as_index=False)
             .agg(revenue=("revenue", "sum"), rows=("revenue", "size"))
             .sort_values("revenue", ascending=False))
    total = out["revenue"].sum()
    out["share_pct"] = 100 * out["revenue"] / total if total else 0.0
    return out.reset_index(drop=True)
