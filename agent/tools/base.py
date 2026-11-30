"""Shared building blocks for agent tools.

A tool = a name, a description, a JSON schema for its input, and a Python function.
Claude only sees the name, description and schema; it can ASK for a tool call,
but our code decides whether and how it runs (see registry.execute_tool).
"""

import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable

import numpy as np
import pandas as pd

MAX_ROWS = 50  # never send more than this many table rows to the model


class ToolInputError(ValueError):
    """The tool was called with invalid input. Sent back to the model so it can retry."""


@dataclass
class ToolContext:
    """Everything a tool may use. Built by our code from the logged-in session, never by the model.

    data:        the active dataset in standard columns (already company-scoped)
    company_id:  for tools that save something (reports)
    evidence:    every tool result of this conversation, by evidence id
    """
    data: pd.DataFrame
    company_id: int
    dataset_id: int
    evidence: dict[str, dict] = field(default_factory=dict)

    def add_evidence(self, tool: str, tool_input: dict, result: dict) -> str:
        evidence_id = f"E{len(self.evidence) + 1}"
        self.evidence[evidence_id] = {"tool": tool, "input": tool_input, "result": result}
        return evidence_id


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict
    func: Callable[..., dict]
    requires_approval: bool = False  # True = a human must approve before it runs (Phase 8)

    def schema_for_claude(self) -> dict:
        """The exact shape the Claude API expects in its `tools` parameter."""
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}


# ---------- helpers to make results JSON-safe and small ----------

def to_jsonable(value: Any) -> Any:
    """Convert numpy/pandas values to plain Python, rounding floats to 2 decimals."""
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return None if math.isnan(value) or math.isinf(value) else round(float(value), 2)
    if value is pd.NA or value is pd.NaT:
        return None
    return value


def table(df: pd.DataFrame, limit: int = MAX_ROWS) -> dict:
    """A DataFrame as {'rows': [...], 'total_rows': n, 'truncated': bool}."""
    rows = df.head(limit).to_dict(orient="records")
    return {"rows": to_jsonable(rows), "total_rows": int(len(df)), "truncated": len(df) > limit}
