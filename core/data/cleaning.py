"""Data cleaning as a list of small, named operations.

How it works:
1. propose_operations() looks at a quality report and SUGGESTS operations.
2. The user approves or rejects each one in the Data Quality page.
3. apply_operations() runs only the approved ones on a COPY of the data.

There is no eval/exec: an operation is just a name + parameters, and the name must be
one of the functions in OPERATIONS below. This is the same "controlled functions"
idea the AI agent tools will use later.
"""

from dataclasses import asdict, dataclass, field

import pandas as pd

from core.data.profiler import to_datetime, to_number


@dataclass
class CleaningOperation:
    op_type: str                      # key in OPERATIONS
    params: dict = field(default_factory=dict)
    description: str = ""             # human-readable explanation for the UI
    affected_rows: int = 0            # how many rows will change (preview)

    def to_dict(self) -> dict:
        return asdict(self)


# ---------- The operations (each returns a NEW DataFrame) ----------

def drop_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    return df.drop_duplicates().reset_index(drop=True)


def trim_whitespace(df: pd.DataFrame, column: str) -> pd.DataFrame:
    out = df.copy()
    mask = out[column].notna()
    out.loc[mask, column] = out.loc[mask, column].astype(str).str.strip()
    return out


def convert_numeric(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Invalid numbers become empty (NaN), so they can be handled by fill/drop next."""
    out = df.copy()
    out[column] = to_number(out[column])
    return out


def convert_datetime(df: pd.DataFrame, column: str) -> pd.DataFrame:
    out = df.copy()
    out[column] = to_datetime(out[column])
    return out


def fill_missing(df: pd.DataFrame, column: str, strategy: str) -> pd.DataFrame:
    """strategy: 'median', 'zero' or 'unknown' (text placeholder)."""
    out = df.copy()
    if strategy == "median":
        out[column] = to_number(out[column]).fillna(to_number(out[column]).median())
    elif strategy == "zero":
        out[column] = to_number(out[column]).fillna(0)
    elif strategy == "unknown":
        out[column] = out[column].fillna("Unknown")
    else:
        raise ValueError(f"Unknown fill strategy '{strategy}'.")
    return out


def drop_missing_rows(df: pd.DataFrame, column: str) -> pd.DataFrame:
    return df.dropna(subset=[column]).reset_index(drop=True)


def drop_negative_rows(df: pd.DataFrame, column: str) -> pd.DataFrame:
    return df[~(to_number(df[column]) < 0)].reset_index(drop=True)


OPERATIONS = {
    "drop_duplicates": drop_duplicates,
    "trim_whitespace": trim_whitespace,
    "convert_numeric": convert_numeric,
    "convert_datetime": convert_datetime,
    "fill_missing": fill_missing,
    "drop_missing_rows": drop_missing_rows,
    "drop_negative_rows": drop_negative_rows,
}


def apply_operation(df: pd.DataFrame, op: CleaningOperation) -> pd.DataFrame:
    """Run one operation. Unknown names are rejected instead of executed."""
    func = OPERATIONS.get(op.op_type)
    if func is None:
        raise ValueError(f"Unknown cleaning operation '{op.op_type}'.")
    return func(df, **op.params)


def apply_operations(df: pd.DataFrame, ops: list[CleaningOperation]) -> pd.DataFrame:
    """Apply approved operations in order. The input DataFrame is not modified."""
    result = df.copy()
    for op in ops:
        result = apply_operation(result, op)
    return result


# ---------- Suggestions ----------

def propose_operations(df: pd.DataFrame, report: dict) -> list[CleaningOperation]:
    """Suggest fixes based on a quality report. Nothing is applied here."""
    ops: list[CleaningOperation] = []

    if report["duplicate_rows"]:
        n = report["duplicate_rows"]
        ops.append(CleaningOperation("drop_duplicates", {}, f"Remove {n} exact duplicate rows.", n))

    for col in report["column_profiles"]:
        name, kind = col["name"], col["inferred_type"]

        if col["has_extra_spaces"]:
            text = df[name].dropna().astype(str)
            n = int((text != text.str.strip()).sum())
            ops.append(CleaningOperation("trim_whitespace", {"column": name},
                                         f"Trim spaces around values in '{name}'.", n))

        if kind == "numeric" and (col["invalid"] or not pd.api.types.is_numeric_dtype(df[name])):
            examples = ", ".join(col["invalid_examples"][:3])
            note = f" {col['invalid']} invalid values (e.g. {examples}) become empty." if col["invalid"] else ""
            ops.append(CleaningOperation("convert_numeric", {"column": name},
                                         f"Store '{name}' as numbers.{note}", col["invalid"]))
        if kind == "datetime" and (col["invalid"] or not pd.api.types.is_datetime64_any_dtype(df[name])):
            examples = ", ".join(col["invalid_examples"][:3])
            note = f" {col['invalid']} invalid dates (e.g. {examples}) become empty." if col["invalid"] else ""
            ops.append(CleaningOperation("convert_datetime", {"column": name},
                                         f"Store '{name}' as dates.{note}", col["invalid"]))

        # Missing values: invalid values will also be missing after conversion.
        missing_after = col["missing"] + col["invalid"]
        if missing_after:
            if kind == "numeric":
                ops.append(CleaningOperation("fill_missing", {"column": name, "strategy": "median"},
                                             f"Fill {missing_after} empty values in '{name}' with the median (changes totals; prefer for non-money columns).",
                                             missing_after))
            elif kind in ("category", "text"):
                ops.append(CleaningOperation("fill_missing", {"column": name, "strategy": "unknown"},
                                             f"Fill {missing_after} empty values in '{name}' with 'Unknown'.",
                                             missing_after))
            ops.append(CleaningOperation("drop_missing_rows", {"column": name},
                                         f"Remove {missing_after} rows where '{name}' is empty.",
                                         missing_after))

        if kind == "numeric" and col.get("negative"):
            ops.append(CleaningOperation("drop_negative_rows", {"column": name},
                                         f"Remove {col['negative']} rows with a negative '{name}'.",
                                         col["negative"]))
    return ops


def conflicting_choices(approved: list[CleaningOperation]) -> list[str]:
    """Columns where the user approved BOTH filling and removing empty values.

    Filling runs first, so the removal would then do nothing. The UI warns about this.
    """
    filled = {op.params.get("column") for op in approved if op.op_type == "fill_missing"}
    dropped = {op.params.get("column") for op in approved if op.op_type == "drop_missing_rows"}
    return sorted(filled & dropped)
