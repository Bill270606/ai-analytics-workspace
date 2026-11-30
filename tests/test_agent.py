"""Phase 7 checks: the tool-calling loop (with a FAKE Claude, so no API key or money
is needed), error handling, and the demo engine."""

import json
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2 as httpx  # the HTTP library the anthropic SDK uses
import pandas as pd
import pytest

from agent import agent_engine
from agent.client import AgentError, create_message
from agent.demo_agent import plan_tools, run_demo_agent
from agent.runner import run_agent
from agent.service import ask
from agent.tools.base import ToolContext
from config import settings
from core.data import loader, schema
from core.visualization.charts import chart_from_spec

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


# ---------- a fake Claude client ----------

def text(t):
    return SimpleNamespace(type="text", text=t)


def tool_use(id_, name, tool_input):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=tool_input)


def response(stop_reason, *blocks):
    return SimpleNamespace(stop_reason=stop_reason, content=list(blocks))


class FakeClient:
    """Plays back prepared responses and records every request it receives."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        # Copy the message list: the runner keeps appending to the same list.
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        if callable(self.responses[0]):
            return self.responses[0]()
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


# ---------- the tool loop ----------

def test_loop_runs_tools_and_returns_answer(ctx):
    client = FakeClient([
        response("tool_use", text("Let me check."),
                 tool_use("t1", "analyze_revenue", {"group_by": "region"}),
                 tool_use("t2", "generate_visualization", {"metric": "revenue", "group_by": "region"})),
        response("end_turn", text("North leads [E1].")),
    ])
    history = []
    result = run_agent("Which region is best?", history, ctx, client)

    assert result.answer == "North leads [E1]."
    assert result.engine == "claude" and result.stop_reason == "end_turn"
    assert [c.evidence_id for c in result.tool_calls] == ["E1", "E2"]
    assert len(result.charts) == 1 and result.charts[0]["data"]

    # Second request: assistant content kept whole, then ONE user message with BOTH results.
    second = client.requests[1]["messages"]
    assert second[1]["role"] == "assistant" and len(second[1]["content"]) == 3
    results = second[2]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"]
    assert all(r["type"] == "tool_result" and r["is_error"] is False for r in results)
    assert json.loads(results[0]["content"])["evidence_id"] == "E1"
    # Request settings: current model, tools sent, effort set.
    assert client.requests[0]["model"] == settings.CHAT_MODEL
    assert len(client.requests[0]["tools"]) == 10
    assert client.requests[0]["output_config"] == {"effort": settings.CHAT_EFFORT}


def test_tool_errors_are_sent_back_with_is_error(ctx):
    client = FakeClient([
        response("tool_use", tool_use("t1", "analyze_revenue", {"group_by": "salary"})),
        response("end_turn", text("That breakdown is not available.")),
    ])
    result = run_agent("Revenue by salary?", [], ctx, client)
    sent = client.requests[1]["messages"][-1]["content"][0]
    assert sent["is_error"] is True and "error" in json.loads(sent["content"])
    assert result.tool_calls[0].evidence_id is None and result.tool_calls[0].error


def test_unknown_tool_is_rejected_not_run(ctx):
    client = FakeClient([
        response("tool_use", tool_use("t1", "run_python", {"code": "import os"})),
        response("end_turn", text("ok")),
    ])
    run_agent("hack", [], ctx, client)
    sent = client.requests[1]["messages"][-1]["content"][0]
    assert sent["is_error"] is True


def test_tool_call_limit_is_enforced(ctx, monkeypatch):
    monkeypatch.setattr(settings, "MAX_TOOL_CALLS_PER_QUESTION", 3)
    # The fake model asks for a tool forever.
    client = FakeClient([lambda: response("tool_use", tool_use("t", "inspect_dataset", {}))])
    result = run_agent("loop", [], ctx, client)
    assert result.stop_reason == "tool_limit"
    assert len(result.tool_calls) == 3
    assert len(client.requests) == 3 + 2


def test_refusal_and_max_tokens(ctx):
    refused = run_agent("x", [], ctx, FakeClient([response("refusal")]))
    assert refused.stop_reason == "refusal" and "declined" in refused.answer
    cut = run_agent("x", [], ctx, FakeClient([response("max_tokens", text("Partial"))]))
    assert cut.stop_reason == "max_tokens" and cut.answer.startswith("Partial")


def test_history_keeps_previous_turns(ctx):
    client = FakeClient([response("end_turn", text("first")), response("end_turn", text("second"))])
    history = []
    run_agent("q1", history, ctx, client)
    run_agent("q2", history, ctx, client)
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]
    assert len(client.requests[1]["messages"]) == 3


# ---------- error handling ----------

def _api_error(cls, status):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("boom", response=httpx.Response(status, request=req), body=None)


@pytest.mark.parametrize("error, words", [
    (_api_error(anthropic.AuthenticationError, 401), "API key"),
    (_api_error(anthropic.RateLimitError, 429), "busy"),
    (_api_error(anthropic.NotFoundError, 404), "not found"),
    (_api_error(anthropic.InternalServerError, 500), "500"),
    (anthropic.APIConnectionError(request=httpx.Request("POST", "https://x")), "internet"),
])
def test_api_errors_become_friendly_messages(error, words):
    def raise_error(**_):
        raise error
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=raise_error)))
    with pytest.raises(AgentError, match=words):
        create_message(client, system="s", messages=[], tools=[])


def test_failed_turn_is_removed_from_history(ctx):
    def raise_error(**_):
        raise _api_error(anthropic.RateLimitError, 429)
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=raise_error)))
    history = [{"role": "user", "content": "old"}, {"role": "assistant", "content": [text("ok")]}]
    with pytest.raises(AgentError):
        ask("new question", history, ctx, client)
    assert len(history) == 2


def test_empty_and_huge_questions_rejected(ctx):
    with pytest.raises(AgentError):
        ask("   ", [], ctx)
    with pytest.raises(AgentError):
        ask("x" * 5000, [], ctx)


# ---------- engine choice and demo mode ----------

def test_engine_depends_on_api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert agent_engine() == "demo"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    assert agent_engine() == "claude"


@pytest.mark.parametrize("question, first_tool", [
    ("Why did revenue decrease last month?", "analyze_sales_trends"),
    ("Tại sao doanh thu giảm?", "analyze_sales_trends"),
    ("Which products have the lowest profit margin?", "analyze_profit"),
    ("Sản phẩm nào bán chạy nhất?", "analyze_products"),
    ("Khách hàng nào giá trị nhất?", "analyze_customers"),
    ("Which region performs best?", "analyze_revenue"),
    ("Rủi ro kinh doanh là gì?", "detect_anomalies"),
    ("Đề xuất chiến lược tăng doanh thu", "analyze_sales_trends"),
    ("hello", "inspect_dataset"),
])
def test_demo_routing(question, first_tool):
    assert plan_tools(question)[0][0] == first_tool


@pytest.mark.parametrize("question", [
    "Why did revenue decrease last month?", "Which products have the lowest profit margin?",
    "Who are our best customers?", "Which region performs best?", "What are the risks?",
    "Recommend strategies", "Create a report", "Any anomalies?", "hello",
])
def test_demo_answers_cite_evidence(ctx, question):
    result = run_demo_agent(question, ctx)
    assert result.engine == "demo"
    assert "[E1]" in result.answer and "Could not run" not in result.answer
    # Every cited id exists in the evidence store.
    for call in result.tool_calls:
        assert call.evidence_id in ctx.evidence


def test_demo_numbers_match_tool_results(ctx):
    result = run_demo_agent("Which region performs best?", ctx)
    total = ctx.evidence["E1"]["result"]["total_revenue"]
    assert f"{total:,.2f}" in result.answer


def test_chart_specs_render(ctx):
    result = run_demo_agent("Why did revenue drop?", ctx)
    fig = chart_from_spec(result.charts[0])
    assert len(fig.data) == 1 and len(fig.data[0].x) > 0
    bar = chart_from_spec(run_demo_agent("best region", ctx).charts[0])
    assert bar.data[0].orientation == "h"
