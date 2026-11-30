"""The tool-calling loop (Claude engine).

    user question
        -> Claude (with tool schemas)
        -> stop_reason == "tool_use"?  run each requested tool with execute_tool(),
           send ALL results back in one message, ask Claude again
        -> stop_reason == "end_turn": final answer

We write this loop ourselves (instead of the SDK's tool runner) because we need
control at every step: a cap on tool calls, evidence tracking, and, in Phase 8,
pausing for human approval.
"""

import json

from agent.client import create_message
from agent.prompts import SYSTEM_PROMPT
from agent.result import AgentResult, ToolCallRecord
from agent.tools.base import ToolContext
from agent.tools.registry import execute_tool, tool_schemas
from config import settings


def run_agent(question: str, history: list, ctx: ToolContext, client) -> AgentResult:
    """Answer one question.

    history: the API-format conversation so far. It is extended IN PLACE with this
             turn (assistant content blocks are kept whole, as the API requires).
    client:  an anthropic.Anthropic (or a fake one in tests).
    """
    history.append({"role": "user", "content": question})
    tools = tool_schemas()
    records: list[ToolCallRecord] = []
    charts: list[dict] = []

    # Hard stop for a model that keeps calling tools past the limit.
    max_rounds = settings.MAX_TOOL_CALLS_PER_QUESTION + 2
    for _ in range(max_rounds):
        response = create_message(client, system=SYSTEM_PROMPT, messages=history, tools=tools)
        # Keep the full content (text, thinking, tool_use blocks) for the next request.
        history.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "refusal":
            return _finish("The AI declined this request. Try rephrasing it as a business question.",
                           records, charts, "refusal")
        if response.stop_reason == "max_tokens":
            return _finish(_text(response) + "\n\n_(The answer was cut off. Ask a narrower question.)_",
                           records, charts, "max_tokens")
        if response.stop_reason == "pause_turn":
            continue
        if response.stop_reason != "tool_use":
            return _finish(_text(response), records, charts, response.stop_reason)

        # Run every requested tool, then send all results back in ONE user message.
        results = []
        for block in (b for b in response.content if b.type == "tool_use"):
            if len(records) >= settings.MAX_TOOL_CALLS_PER_QUESTION:
                output = {"error": "Tool call limit reached. Answer with the evidence you already have."}
            else:
                output = execute_tool(block.name, block.input, ctx)
                records.append(ToolCallRecord(block.name, block.input, output.get("evidence_id"),
                                              output.get("error")))
                if block.name == "generate_visualization" and "result" in output:
                    charts.append(output["result"]["chart"])
            results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": json.dumps(output, ensure_ascii=False),
                "is_error": "error" in output,
            })
        history.append({"role": "user", "content": results})

    return _finish("I could not finish this analysis within the tool-call limit. "
                   "Try splitting the question into smaller ones.", records, charts, "tool_limit")


def _text(response) -> str:
    return "\n".join(b.text for b in response.content if b.type == "text").strip()


def _finish(answer, records, charts, stop_reason) -> AgentResult:
    return AgentResult(answer=answer or "(No answer.)", tool_calls=records, charts=charts,
                       engine="claude", stop_reason=stop_reason)
