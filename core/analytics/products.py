"""Product performance."""

import pandas as pd

from core.analytics import require


def top_products(df: pd.DataFrame, n: int = 10, by: str = "revenue") -> pd.DataFrame:
    """Top `n` products by revenue, profit or quantity, with all three measures when available."""
    if by not in ("revenue", "profit", "quantity"):
        raise ValueError("by must be revenue, profit or quantity")
    require(df, "product", by)
    measures = [c for c in ("revenue", "profit", "quantity") if c in df and df[c].notna().any()]
    out = df.groupby("product", as_index=False)[measures].sum()
    if "profit" in out:
        out["margin_pct"] = (100 * out["profit"] / out["revenue"]).where(out["revenue"] != 0)
    return out.sort_values(by, ascending=False).head(n).reset_index(drop=True)
