"""Data profiling: what is in the dataset and what is wrong with it.

profile_dataframe() returns a plain dict (JSON-friendly) so it can be stored in the
quality_reports table and shown in the UI. It never changes the DataFrame.
"""

import pandas as pd

# A column counts as numeric/date if at least this share of its non-empty values convert.
TYPE_THRESHOLD = 0.8
MAX_EXAMPLES = 5


def infer_column_type(series: pd.Series) -> str:
    """Guess the business type of a column: numeric, datetime, boolean, category or text.

    We look at the values, not only the pandas dtype, because CSV files often store
    numbers or dates as text (e.g. "1,200" or "2024-01-05").
    """
    values = series.dropna()
    if values.empty:
        return "empty"
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"

    as_text = values.astype(str).str.strip()
    if _share_converted(to_number(as_text)) >= TYPE_THRESHOLD:
        return "numeric"
    if _share_converted(to_datetime(as_text)) >= TYPE_THRESHOLD:
        return "datetime"
    if as_text.nunique() <= max(20, int(len(as_text) * 0.05)):
        return "category"
    return "text"


def to_number(series: pd.Series) -> pd.Series:
    """Convert text like '1,200.50' or ' 300 ' to numbers. Unconvertible values become NaN."""
    if pd.api.types.is_numeric_dtype(series):
        return series
    cleaned = series.astype(str).str.strip().str.replace(",", "", regex=False)
    return pd.to_numeric(cleaned, errors="coerce")


def to_datetime(series: pd.Series) -> pd.Series:
    """Convert text to dates. Unconvertible values become NaT (missing date)."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    return pd.to_datetime(series, errors="coerce", format="mixed")


def _share_converted(converted: pd.Series) -> float:
    return float(converted.notna().mean()) if len(converted) else 0.0


def profile_column(series: pd.Series) -> dict:
    """Profile one column: type, missing values, unique values, invalid values."""
    inferred = infer_column_type(series)
    missing = int(series.isna().sum())
    non_missing = series.dropna()

    # Invalid = present, but cannot be read as the column's inferred type.
    invalid_mask = pd.Series(False, index=non_missing.index)
    if inferred == "numeric":
        invalid_mask = to_number(non_missing).isna()
    elif inferred == "datetime":
        invalid_mask = to_datetime(non_missing.astype(str)).isna()
    invalid_values = non_missing[invalid_mask]

    info = {
        "name": str(series.name),
        "pandas_dtype": str(series.dtype),
        "inferred_type": inferred,
        "missing": missing,
        "missing_pct": round(100 * missing / len(series), 2) if len(series) else 0.0,
        "unique": int(series.nunique(dropna=True)),
        "invalid": int(invalid_mask.sum()),
        "invalid_examples": [str(v) for v in invalid_values.unique()[:MAX_EXAMPLES]],
        "has_extra_spaces": False,
    }
    if inferred in ("category", "text"):
        text = non_missing.astype(str)
        info["has_extra_spaces"] = bool((text != text.str.strip()).any())
    if inferred == "numeric":
        numbers = to_number(non_missing).dropna()
        if not numbers.empty:
            info.update(min=float(numbers.min()), max=float(numbers.max()),
                        mean=float(numbers.mean()), negative=int((numbers < 0).sum()))
    return info


def profile_dataframe(df: pd.DataFrame) -> dict:
    """Build the full data quality report for a DataFrame."""
    columns = [profile_column(df[c]) for c in df.columns]
    duplicate_rows = int(df.duplicated().sum())
    missing_cells = int(df.isna().sum().sum())
    invalid_cells = sum(c["invalid"] for c in columns)
    total_cells = int(df.size) or 1

    # Simple 0-100 score: share of cells that are present and valid, minus duplicates.
    bad_share = (missing_cells + invalid_cells) / total_cells + duplicate_rows / max(len(df), 1)
    score = max(0.0, round(100 * (1 - bad_share), 1))

    return {
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "duplicate_rows": duplicate_rows,
        "missing_cells": missing_cells,
        "invalid_cells": int(invalid_cells),
        "quality_score": score,
        "column_profiles": columns,
    }
