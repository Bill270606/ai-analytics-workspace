"""Analysis functions (pure Pandas/NumPy). Single source of numbers for the dashboard and the agent.

Every function takes a STANDARD DataFrame (see core.data.schema) and returns plain
numbers or a small DataFrame. No Streamlit, no Plotly, no database here, which makes
these functions easy to test and safe for the AI agent tools to reuse in Phase 6.
"""


class MissingColumnsError(ValueError):
    """The dataset lacks columns needed for an analysis. The message is user-friendly."""


def require(df, *columns: str) -> None:
    """Raise MissingColumnsError if any of the standard columns is absent or all empty."""
    missing = [c for c in columns if c not in df.columns or df[c].isna().all()]
    if missing:
        raise MissingColumnsError(
            "This analysis needs: " + ", ".join(missing) + ". Map them on the Data Management page."
        )
