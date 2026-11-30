"""The standard business schema and column mapping.

Every company names its columns differently ("Sales", "Doanh thu", "Revenue"...).
The user maps their columns to these standard names once; after that, the dashboard
and the agent tools only ever use the standard names.
"""

import re
import unicodedata

import pandas as pd

from core.data.profiler import to_datetime, to_number

# name -> (type, required, description, aliases used to auto-suggest a mapping)
STANDARD_COLUMNS: dict[str, dict] = {
    "order_id":    {"type": "text",     "required": False, "label": "Order ID",
                    "aliases": ["order id", "order no", "invoice", "ma don hang", "so hoa don"]},
    "order_date":  {"type": "datetime", "required": True,  "label": "Order date",
                    "aliases": ["date", "order date", "ngay", "ngay dat hang", "transaction date"]},
    "customer_id": {"type": "text",     "required": False, "label": "Customer",
                    "aliases": ["customer", "customer id", "customer name", "client", "khach hang"]},
    "product":     {"type": "text",     "required": False, "label": "Product",
                    "aliases": ["product", "product name", "item", "sku", "san pham"]},
    "category":    {"type": "text",     "required": False, "label": "Category",
                    "aliases": ["category", "product category", "danh muc", "loai"]},
    "region":      {"type": "text",     "required": False, "label": "Region",
                    "aliases": ["region", "area", "city", "province", "khu vuc", "vung"]},
    "quantity":    {"type": "numeric",  "required": False, "label": "Quantity",
                    "aliases": ["quantity", "qty", "units", "so luong"]},
    "revenue":     {"type": "numeric",  "required": True,  "label": "Revenue",
                    "aliases": ["revenue", "sales", "amount", "total", "doanh thu", "thanh tien"]},
    "cost":        {"type": "numeric",  "required": False, "label": "Cost",
                    "aliases": ["cost", "cogs", "chi phi", "gia von"]},
    "profit":      {"type": "numeric",  "required": False, "label": "Profit",
                    "aliases": ["profit", "margin amount", "loi nhuan"]},
}


def normalize_name(name: str) -> str:
    """'Ngày Đặt_Hàng ' -> 'ngay dat hang'. Removes accents, punctuation and extra spaces."""
    text = unicodedata.normalize("NFKD", str(name)).replace("đ", "d").replace("Đ", "D")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^a-zA-Z0-9]+", " ", text).strip().lower()
    return text


def suggest_mapping(columns: list[str]) -> dict[str, str]:
    """Guess {standard_name: source_column} from column names. The user reviews it in the UI."""
    mapping: dict[str, str] = {}
    used: set[str] = set()
    normalized = {c: normalize_name(c) for c in columns}
    for std, spec in STANDARD_COLUMNS.items():
        candidates = [std.replace("_", " ")] + spec["aliases"]
        # Exact matches first, then "contains" matches.
        for match in (lambda n, a: n == a, lambda n, a: a in n):
            found = next((c for c, n in normalized.items()
                          if c not in used and any(match(n, a) for a in candidates)), None)
            if found:
                mapping[std] = found
                used.add(found)
                break
    return mapping


def validate_mapping(mapping: dict[str, str], columns: list[str]) -> list[str]:
    """Return a list of problems with a mapping (empty list = OK)."""
    errors = []
    for std, spec in STANDARD_COLUMNS.items():
        if spec["required"] and not mapping.get(std):
            errors.append(f"'{spec['label']}' is required.")
    for std, source in mapping.items():
        if std not in STANDARD_COLUMNS:
            errors.append(f"Unknown standard column '{std}'.")
        elif source and source not in columns:
            errors.append(f"Column '{source}' is not in the dataset.")
    sources = [s for s in mapping.values() if s]
    if len(sources) != len(set(sources)):
        errors.append("The same source column is mapped twice.")
    return errors


def apply_mapping(df: pd.DataFrame, mapping: dict[str, str]) -> pd.DataFrame:
    """Return a NEW DataFrame with standard column names and types.

    - Only mapped columns are kept.
    - Numbers and dates are converted; invalid values become empty (NaN/NaT).
    - If profit is not mapped but revenue and cost are, profit = revenue - cost.
    """
    out = pd.DataFrame(index=df.index)
    for std, source in mapping.items():
        if not source:
            continue
        kind = STANDARD_COLUMNS[std]["type"]
        col = df[source]
        if kind == "numeric":
            out[std] = to_number(col)
        elif kind == "datetime":
            out[std] = to_datetime(col)
        else:
            out[std] = col.astype("string").str.strip()
    if "profit" not in out and {"revenue", "cost"} <= set(out.columns):
        out["profit"] = out["revenue"] - out["cost"]
    return out


def business_rule_issues(standard_df: pd.DataFrame) -> list[dict]:
    """Business checks that only make sense once we know what each column means."""
    issues = []
    for col in ("quantity", "revenue", "cost"):
        if col in standard_df:
            n = int((standard_df[col] < 0).sum())
            if n:
                issues.append({"column": col, "rule": "negative", "rows": n,
                               "message": f"{n} rows have a negative {col}."})
    if "order_date" in standard_df:
        future = int((standard_df["order_date"] > pd.Timestamp.now()).sum())
        if future:
            issues.append({"column": "order_date", "rule": "future_date", "rows": future,
                           "message": f"{future} rows have an order date in the future."})
    return issues
