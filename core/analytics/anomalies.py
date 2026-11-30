"""Anomaly detection on revenue over time.

Two classic, explainable methods (no black box):
- z-score: how many standard deviations a period is from the average.
- IQR: outside [Q1 - 1.5*IQR, Q3 + 1.5*IQR], the rule used by box plots.
"""

import numpy as np
import pandas as pd

from core.analytics import require
from core.analytics.trends import revenue_over_time


def detect_revenue_anomalies(df: pd.DataFrame, freq: str = "D", method: str = "zscore",
                             threshold: float = 3.0) -> pd.DataFrame:
    """Periods whose revenue is unusually high or low.

    Returns one row per anomalous period with its revenue, the expected (mean or median)
    value, the score and the direction ('high' / 'low'). Empty DataFrame = nothing unusual.
    """
    require(df, "order_date", "revenue")
    if method not in ("zscore", "iqr"):
        raise ValueError("method must be 'zscore' or 'iqr'")
    series = revenue_over_time(df, freq)
    values = series["revenue"].to_numpy(dtype=float)
    if len(values) < 4:
        return series.iloc[0:0].assign(expected=[], score=[], direction=[])

    if method == "zscore":
        mean, std = values.mean(), values.std(ddof=0)
        scores = (values - mean) / std if std else np.zeros_like(values)
        mask = np.abs(scores) >= threshold
        expected = np.full_like(values, mean)
    else:
        q1, q3 = np.percentile(values, [25, 75])
        iqr = q3 - q1
        low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        mask = (values < low) | (values > high)
        # Score = distance outside the fence, in IQR units.
        scores = np.where(values > high, (values - high) / (iqr or 1), (values - low) / (iqr or 1))
        expected = np.full_like(values, np.median(values))

    out = series.assign(expected=expected, score=scores)[mask]
    out["direction"] = np.where(out["revenue"] > out["expected"], "high", "low")
    return out.reset_index(drop=True)


def numeric_summary(df: pd.DataFrame, column: str, group_by: str | None = None) -> pd.DataFrame:
    """Count, mean, median, std, min, max, total for one numeric column, optionally per group."""
    require(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"'{column}' is not a numeric column.")
    stats = ["count", "mean", "median", "std", "min", "max", "sum"]
    if group_by:
        require(df, group_by)
        return df.groupby(group_by)[column].agg(stats).reset_index()
    return df[column].agg(stats).to_frame().T.reset_index(drop=True)
