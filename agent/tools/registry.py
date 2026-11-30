"""The tool registry: JSON schemas for Claude + safe execution.

execute_tool() is the ONLY way a tool runs:
1. the name must be in TOOLS (anything else is refused, nothing is executed);
2. the input is validated against the tool's schema (types, enums, ranges, no extra keys);
3. the function runs on the company-scoped data in ToolContext;
4. the result gets an evidence id, so every number in an answer can be traced back.
"""

import re

from agent.tools import analysis_tools as t
from agent.tools.base import Tool, ToolContext, ToolInputError
from core.analytics import MissingColumnsError

# ---------- reusable schema pieces ----------

FILTERS = {
    "start_date": {"type": "string", "format": "date", "description": "Only rows on/after this date (YYYY-MM-DD)."},
    "end_date": {"type": "string", "format": "date", "description": "Only rows on/before this date (YYYY-MM-DD)."},
    "regions": {"type": "array", "items": {"type": "string"}, "description": "Only these regions."},
    "categories": {"type": "array", "items": {"type": "string"}, "description": "Only these categories."},
}
TOP_N = {"type": "integer", "minimum": 1, "maximum": 50, "description": "How many rows to return."}
TIME = ["day", "week", "month", "quarter"]
NUMERIC = ["revenue", "cost", "profit", "quantity"]


def schema(properties: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": properties, "required": required or [],
            "additionalProperties": False}


TOOLS: dict[str, Tool] = {tool.name: tool for tool in [
    Tool("inspect_dataset",
         "Describe the active dataset: available columns, row count, date range, region and category "
         "names, missing values. Call this first to know what can be analysed.",
         schema({}), t.inspect_dataset),
    Tool("calculate_statistics",
         "Count, mean, median, standard deviation, min, max and total of a numeric column, "
         "optionally per group.",
         schema({"column": {"type": "string", "enum": NUMERIC},
                 "group_by": {"type": "string", "enum": t.DIMENSIONS}, **FILTERS}, ["column"]),
         t.calculate_statistics),
    Tool("analyze_revenue",
         "Total revenue and revenue per time period (with growth %) or per region/category/product/customer.",
         schema({"group_by": {"type": "string", "enum": TIME + t.DIMENSIONS}, "top_n": TOP_N, **FILTERS}),
         t.analyze_revenue),
    Tool("analyze_profit",
         "Total profit and margin, and profit/margin per month or per region/category/product/customer, "
         "including the lowest-margin groups.",
         schema({"group_by": {"type": "string", "enum": ["month"] + t.DIMENSIONS}, "top_n": TOP_N, **FILTERS}),
         t.analyze_profit),
    Tool("analyze_customers",
         "Number of customers, repeat-customer share, revenue per customer, and the top customers "
         "with their share of revenue (concentration risk).",
         schema({"top_n": TOP_N, **FILTERS}), t.analyze_customers),
    Tool("analyze_products",
         "Rank products by revenue, profit or quantity. Set worst=true for the weakest products.",
         schema({"rank_by": {"type": "string", "enum": ["revenue", "profit", "quantity"]},
                 "top_n": TOP_N, "worst": {"type": "boolean"}, **FILTERS}),
         t.analyze_products),
    Tool("analyze_sales_trends",
         "Monthly revenue/profit/orders trend, growth of the last complete month vs the previous one, "
         "and which regions, categories and products drove that change. Use for 'why did sales change'.",
         schema({**FILTERS}), t.analyze_sales_trends),
    Tool("detect_anomalies",
         "Find days/weeks/months with unusually high or low revenue (z-score or IQR).",
         schema({"frequency": {"type": "string", "enum": TIME},
                 "method": {"type": "string", "enum": ["zscore", "iqr"]},
                 "threshold": {"type": "number", "minimum": 1, "maximum": 6}, **FILTERS}),
         t.detect_anomalies),
    Tool("generate_visualization",
         "Create a chart for the user from computed data. Use when a chart makes the answer clearer.",
         schema({"metric": {"type": "string", "enum": ["revenue", "profit", "margin_pct", "orders"]},
                 "group_by": {"type": "string", "enum": TIME[1:] + t.DIMENSIONS},
                 "chart_type": {"type": "string", "enum": sorted(t.CHART_TYPES)},
                 "title": {"type": "string", "maxLength": 120}, "top_n": TOP_N, **FILTERS},
                ["metric", "group_by"]),
         t.generate_visualization),
    Tool("generate_business_report",
         "Draft a business report (KPIs, top segments, weak margins, unusual months). "
         "The user must approve before it is saved.",
         schema({"title": {"type": "string", "maxLength": 120},
                 "focus": {"type": "string", "maxLength": 200}, **FILTERS}, ["title"]),
         t.generate_business_report, requires_approval=True),
]}


def tool_schemas() -> list[dict]:
    """All tool definitions in the format of the Claude API `tools` parameter."""
    return [tool.schema_for_claude() for tool in TOOLS.values()]


# ---------- input validation (a small subset of JSON Schema, enough for our tools) ----------

PY_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool,
            "array": list, "object": dict}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_input(spec: dict, value, path: str = "input") -> None:
    expected = PY_TYPES[spec["type"]]
    # bool is a subclass of int in Python; don't accept True as a number.
    if not isinstance(value, expected) or (spec["type"] in ("integer", "number") and isinstance(value, bool)):
        raise ToolInputError(f"{path} must be of type {spec['type']}.")
    if "enum" in spec and value not in spec["enum"]:
        raise ToolInputError(f"{path} must be one of {spec['enum']}, got {value!r}.")
    if "minimum" in spec and value < spec["minimum"]:
        raise ToolInputError(f"{path} must be >= {spec['minimum']}.")
    if "maximum" in spec and value > spec["maximum"]:
        raise ToolInputError(f"{path} must be <= {spec['maximum']}.")
    if "maxLength" in spec and len(value) > spec["maxLength"]:
        raise ToolInputError(f"{path} is too long.")
    if spec.get("format") == "date" and not DATE_RE.match(value):
        raise ToolInputError(f"{path} must be a date like 2025-01-31.")
    if spec["type"] == "array":
        for i, item in enumerate(value):
            validate_input(spec["items"], item, f"{path}[{i}]")
    if spec["type"] == "object":
        for key in spec.get("required", []):
            if key not in value:
                raise ToolInputError(f"{path}.{key} is required.")
        for key, item in value.items():
            if key not in spec["properties"]:
                raise ToolInputError(f"Unknown parameter '{key}'.")
            validate_input(spec["properties"][key], item, f"{path}.{key}")


def execute_tool(name: str, tool_input: dict, ctx: ToolContext) -> dict:
    """Run one tool safely. Always returns a dict (errors included) that can be sent back to Claude.

    Success: {"evidence_id": "E3", "result": {...}}
    Failure: {"error": "..."}   (the model can read it and try again)
    """
    tool = TOOLS.get(name)
    if tool is None:
        return {"error": f"Unknown tool '{name}'. Available: {', '.join(TOOLS)}."}
    try:
        validate_input(tool.input_schema, tool_input or {})
        result = tool.func(ctx, **(tool_input or {}))
    except (ToolInputError, MissingColumnsError, ValueError) as exc:
        return {"error": str(exc)}
    evidence_id = ctx.add_evidence(name, tool_input or {}, result)
    return {"evidence_id": evidence_id, "result": result}
