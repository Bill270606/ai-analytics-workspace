"""Read and validate uploaded CSV/Excel files.

Validation happens BEFORE anything is saved, so a bad file never reaches storage.
The functions here never modify the data: they only read it into a DataFrame.
"""

import io
from pathlib import Path

import pandas as pd

from config import settings

MAX_ROWS = 1_000_000
# Encodings tried in order. utf-8-sig handles files saved by Excel with a BOM.
CSV_ENCODINGS = ("utf-8-sig", "utf-8", "cp1258", "cp1252", "latin-1")


class DatasetValidationError(ValueError):
    """The uploaded file cannot be used. The message is safe to show to the user."""


def validate_upload(filename: str, size_bytes: int) -> str:
    """Check the file extension and size. Returns the lower-case extension, e.g. '.csv'."""
    ext = Path(filename).suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(settings.ALLOWED_EXTENSIONS))
        raise DatasetValidationError(f"Unsupported file type '{ext or '(none)'}'. Allowed: {allowed}.")
    if size_bytes == 0:
        raise DatasetValidationError("The file is empty.")
    if size_bytes > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise DatasetValidationError(f"The file is larger than {settings.MAX_UPLOAD_MB} MB.")
    return ext


def read_table(data: bytes, ext: str) -> pd.DataFrame:
    """Parse file bytes into a DataFrame and check that it looks like a table.

    Raises DatasetValidationError with a readable message when the file is unusable.
    """
    try:
        if ext == ".csv":
            df = _read_csv(data)
        elif ext == ".xlsx":
            # First sheet only. openpyxl does not execute macros or formulas' external links.
            df = pd.read_excel(io.BytesIO(data), sheet_name=0, engine="openpyxl")
        else:
            raise DatasetValidationError(f"Unsupported file type '{ext}'.")
    except DatasetValidationError:
        raise
    except Exception as exc:  # pandas raises many different error types for broken files
        raise DatasetValidationError(f"Could not read the file: {exc}") from exc

    _check_shape(df)
    # Clean header names only (not the data): strip spaces around column names.
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _read_csv(data: bytes) -> pd.DataFrame:
    """Try several encodings; sep=None lets pandas detect ',' ';' or tab."""
    last_error: Exception | None = None
    for encoding in CSV_ENCODINGS:
        try:
            return pd.read_csv(io.BytesIO(data), encoding=encoding, sep=None, engine="python")
        except UnicodeDecodeError as exc:
            last_error = exc
    raise DatasetValidationError(f"Could not detect the text encoding of the file ({last_error}).")


def _check_shape(df: pd.DataFrame) -> None:
    if df.empty or len(df.columns) == 0:
        raise DatasetValidationError("The file has no data rows.")
    if len(df) > MAX_ROWS:
        raise DatasetValidationError(f"The file has {len(df):,} rows; the limit is {MAX_ROWS:,}.")
    names = [str(c).strip() for c in df.columns]
    # pandas silently renames a repeated header "Sales" to "Sales.1"; treat that as a duplicate.
    mangled = [n for n in names if "." in n and n.rsplit(".", 1)[1].isdigit() and n.rsplit(".", 1)[0] in names]
    if mangled:
        raise DatasetValidationError("Two or more columns have the same name.")
    if any(n == "" or n.startswith("Unnamed:") for n in names):
        raise DatasetValidationError("Some columns have no header name. Check the first row of the file.")
    if len(set(names)) != len(names):
        raise DatasetValidationError("Two or more columns have the same name.")
