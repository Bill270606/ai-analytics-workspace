"""Filtering shared by the dashboard pages (and later by agent tools)."""

from datetime import date

import pandas as pd


def filter_options(df: pd.DataFrame) -> dict:
    """Values available for each filter: date range, regions, categories."""
    dates = df["order_date"].dropna() if "order_date" in df else pd.Series(dtype="datetime64[ns]")
    return {
        "min_date": dates.min().date() if not dates.empty else None,
        "max_date": dates.max().date() if not dates.empty else None,
        "regions": sorted(df["region"].dropna().unique()) if "region" in df else [],
        "categories": sorted(df["category"].dropna().unique()) if "category" in df else [],
    }


def apply_filters(df: pd.DataFrame, start: date | None = None, end: date | None = None,
                  regions: list[str] | None = None, categories: list[str] | None = None) -> pd.DataFrame:
    """Return the rows matching every filter. Empty/None filters mean "all"."""
    mask = pd.Series(True, index=df.index)
    if start is not None:
        mask &= df["order_date"] >= pd.Timestamp(start)
    if end is not None:
        # Include the whole end day.
        mask &= df["order_date"] < pd.Timestamp(end) + pd.Timedelta(days=1)
    if regions:
        mask &= df["region"].isin(regions)
    if categories:
        mask &= df["category"].isin(categories)
    return df[mask]
