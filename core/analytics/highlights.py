"""Key highlights: a few plain-language facts about the data, computed (never guessed).

Each highlight carries the numbers it states, so the page can show them and a test
can check them. Highlights that need a missing column are simply skipped.
"""

import pandas as pd

from core.analytics.revenue import revenue_by
from core.analytics.trends import monthly_totals


def _short(value: float) -> str:
    for limit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= limit:
            return f"{value / limit:,.1f}{suffix}"
    return f"{value:,.0f}"


def _has(df: pd.DataFrame, column: str) -> bool:
    return column in df and df[column].notna().any()


def key_highlights(df: pd.DataFrame) -> list[dict]:
    """Up to five facts: {"icon", "title", "text", "values"} (values = the numbers used)."""
    out = []
    if not _has(df, "revenue") or not df["revenue"].sum():
        return out
    if _has(df, "region"):
        top = revenue_by(df, "region").iloc[0]
        out.append({"icon": "public", "title": "Strongest region",
                    "text": f"{top['region']} brings {top['share_pct']:.1f}% of revenue ({_short(top['revenue'])}).",
                    "values": {"revenue": float(top["revenue"]), "share_pct": float(top["share_pct"])}})
    if _has(df, "product"):
        top = revenue_by(df, "product").iloc[0]
        out.append({"icon": "star", "title": "Best seller",
                    "text": f"{top['product']} earns {_short(top['revenue'])}, "
                            f"{top['share_pct']:.1f}% of all revenue.",
                    "values": {"revenue": float(top["revenue"]), "share_pct": float(top["share_pct"])}})
    if _has(df, "order_date"):
        months = monthly_totals(df)
        if len(months) >= 2:
            best = months.loc[months["revenue"].idxmax()]
            out.append({"icon": "calendar_month", "title": "Best month",
                        "text": f"{best['month']:%b %Y} had the highest revenue: {_short(best['revenue'])}.",
                        "values": {"revenue": float(best["revenue"])}})
    if _has(df, "customer_id"):
        by_customer = revenue_by(df, "customer_id")
        if len(by_customer) > 10:
            share = float(by_customer["share_pct"].head(10).sum())
            out.append({"icon": "group", "title": "Customer concentration",
                        "text": f"The top 10 of {len(by_customer):,} customers bring {share:.1f}% of revenue.",
                        "values": {"share_pct": share, "customers": len(by_customer)}})
    if _has(df, "profit") and _has(df, "category"):
        by_cat = df.groupby("category").agg(revenue=("revenue", "sum"), profit=("profit", "sum"))
        by_cat = by_cat[by_cat["revenue"] > 0]
        if len(by_cat) >= 2:
            margin = 100 * by_cat["profit"] / by_cat["revenue"]
            low = margin.idxmin()
            out.append({"icon": "trending_down", "title": "Lowest margin",
                        "text": f"{low} has the lowest profit margin: {margin[low]:.1f}%.",
                        "values": {"margin_pct": float(margin[low])}})
    return out
