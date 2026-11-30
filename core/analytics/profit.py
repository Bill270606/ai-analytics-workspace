"""Profit and profit margin by dimension."""

import pandas as pd

from core.analytics import require
from core.analytics.revenue import DIMENSIONS


def profit_by(df: pd.DataFrame, dimension: str) -> pd.DataFrame:
    """Revenue, profit and margin % per value of `dimension`, highest profit first."""
    if dimension not in DIMENSIONS:
        raise ValueError(f"dimension must be one of {DIMENSIONS}")
    require(df, dimension, "revenue", "profit")
    out = (df.groupby(dimension, as_index=False)
             .agg(revenue=("revenue", "sum"), profit=("profit", "sum"))
             .sort_values("profit", ascending=False))
    out["margin_pct"] = (100 * out["profit"] / out["revenue"]).where(out["revenue"] != 0)
    return out.reset_index(drop=True)
