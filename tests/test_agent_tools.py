"""Phase 6 checks: every agent tool runs on real sample data, returns small JSON,
agrees with the dashboard numbers, and refuses bad calls."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from agent.tools.base import MAX_ROWS, ToolContext
from agent.tools.registry import TOOLS, execute_tool, tool_schemas
from core.analytics.anomalies import detect_revenue_anomalies
from core.analytics.kpis import compute_kpis
from core.data import loader, schema

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "company_a_sales.csv"
MAPPING = {"order_id": "Order ID", "order_date": "Order Date", "customer_id": "Customer",
           "product": "Product Name", "category": "Category", "region": "Region",
           "quantity": "Qty", "revenue": "Sales", "cost": "Cost"}


@pytest.fixture(scope="module")
def data() -> pd.DataFrame:
    raw = loader.read_table(SAMPLE.read_bytes(), ".csv")
    return schema.apply_mapping(raw, MAPPING)


@pytest.fixture
def ctx(data) -> ToolContext:
    return ToolContext(data=data, company_id=1, dataset_id=1)


# One valid call per tool.
CALLS = {
    "inspect_dataset": {},
    "calculate_statistics": {"column": "revenue", "group_by": "region"},
    "analyze_revenue": {"group_by": "month"},
    "analyze_profit": {"group_by": "category"},
    "analyze_customers": {"top_n": 5},
    "analyze_products": {"rank_by": "profit", "worst": True},
    "analyze_sales_trends": {},
    "detect_anomalies": {"frequency": "week", "method": "iqr"},
    "generate_visualization": {"metric": "revenue", "group_by": "region", "chart_type": "bar"},
    "generate_business_report": {"title": "Monthly review"},
}


def test_there_are_exactly_ten_tools_and_all_have_a_test_call():
    assert set(TOOLS) == set(CALLS) and len(TOOLS) == 10


def test_schemas_match_claude_format():
    for s in tool_schemas():
        assert set(s) == {"name", "description", "input_schema"}
        assert s["input_schema"]["type"] == "object"


@pytest.mark.parametrize("name", list(CALLS))
def test_each_tool_runs_and_returns_json(ctx, name):
    out = execute_tool(name, CALLS[name], ctx)
    assert "error" not in out, out
    assert out["evidence_id"] in ctx.evidence
    json.dumps(out)  # must be serialisable to send to the API


def test_tool_numbers_match_dashboard(ctx, data):
    revenue = execute_tool("analyze_revenue", {"group_by": "region"}, ctx)["result"]
    assert revenue["total_revenue"] == pytest.approx(compute_kpis(data)["total_revenue"], abs=0.01)
    assert sum(r["share_pct"] for r in revenue["breakdown"]["rows"]) == pytest.approx(100, abs=0.1)


def test_filters_are_applied(ctx, data):
    out = execute_tool("analyze_revenue", {"group_by": "category", "regions": ["North"]}, ctx)["result"]
    expected = data.loc[data["region"] == "North", "revenue"].sum()
    assert out["total_revenue"] == pytest.approx(expected, abs=0.01)


def test_results_are_capped(ctx):
    out = execute_tool("analyze_revenue", {"group_by": "customer_id", "top_n": 50}, ctx)["result"]
    assert len(out["breakdown"]["rows"]) <= MAX_ROWS and out["breakdown"]["truncated"]


def test_sales_trends_explains_change(ctx):
    out = execute_tool("analyze_sales_trends", {}, ctx)["result"]
    assert out["compared_months"] == "Oct 2026 vs Sep 2026"
    assert {"region", "category", "product"} <= set(out["change_drivers"])


def test_report_is_marked_as_needing_approval(ctx):
    assert TOOLS["generate_business_report"].requires_approval
    out = execute_tool("generate_business_report", {"title": "Q3"}, ctx)["result"]
    assert "approval" in out["status"]


# ---------- refusals: nothing runs, an error comes back ----------

@pytest.mark.parametrize("name, tool_input", [
    ("run_python", {"code": "import os"}),                          # not a tool
    ("analyze_revenue", {"group_by": "salary"}),                    # not in enum
    ("analyze_revenue", {"group_by": "month", "sql": "DROP"}),      # unknown parameter
    ("analyze_customers", {"top_n": "10"}),                         # wrong type
    ("analyze_customers", {"top_n": 5000}),                         # above maximum
    ("calculate_statistics", {}),                                   # missing required
    ("analyze_revenue", {"start_date": "last month"}),             # bad date format
    ("analyze_revenue", {"start_date": "2099-01-01"}),             # no rows match
])
def test_bad_calls_return_errors(ctx, name, tool_input):
    out = execute_tool(name, tool_input, ctx)
    assert "error" in out and not ctx.evidence


def test_missing_profit_column_is_an_error_not_a_guess(data):
    ctx = ToolContext(data=data.drop(columns=["profit", "cost"]), company_id=1, dataset_id=1)
    assert "error" in execute_tool("analyze_profit", {}, ctx)


def test_anomaly_detector_finds_injected_spike():
    days = pd.date_range("2025-01-01", periods=60, freq="D")
    revenue = np.full(60, 100.0)
    revenue[30] = 1000.0
    found = detect_revenue_anomalies(pd.DataFrame({"order_date": days, "revenue": revenue}))
    assert len(found) == 1 and found.loc[0, "direction"] == "high"
