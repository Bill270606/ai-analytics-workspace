"""The tool-calling loop (Claude engine).

    user question
        -> Claude (with tool schemas)
        -> stop_reason == "tool_use"?  run each requested tool with execute_tool(),
           send ALL results back in one message, ask Claude again
        -> stop_reason == "end_turn": final answer

Human-in-the-loop: the loop can STOP before running tools and return a PendingApproval.
  - review_plan=True: the first set of tool calls is shown to the user as a plan.
  - a tool with requires_approval=True (generate_business_report) always waits.
The UI then calls resume_agent(..., approved=True/False) to continue the same turn.

We write this loop ourselves (instead of the SDK's tool runner) to get this control.
"""

import json

from agent.client import create_message
from agent.prompts import SYSTEM_PROMPT
from agent.result import AgentResult, PendingApproval, PlanStep, ToolCallRecord
from agent.tools.base import ToolContext
from agent.tools.registry import TOOLS, execute_tool, tool_schemas
from config import settings

REJECTED = ("The user rejected this tool call{note}. Do not call it again. "
            "Answer with the evidence you already have, or explain what you would need.")


def run_agent(question: str, history: list, ctx: ToolContext, client, review_plan: bool = False) -> AgentResult:
    """Answer one question.

    history: the API-format conversation so far. It is extended IN PLACE with this
             turn (assistant content blocks are kept whole, as the API requires).
    client:  an anthropic.Anthropic (or a fake one in tests).
    """
    history.append({"role": "user", "content": question})
    state = {"engine": "claude", "records": [], "charts": [], "reports": [], "rounds": 0, "review_plan": review_plan}
    return _loop(history, ctx, client, state)


def resume_agent(pending: PendingApproval, history: list, ctx: ToolContext, client,
                 approved: bool, note: str = "") -> AgentResult:
    """Continue a paused turn. Rejected tools are reported back to Claude as errors."""
    state = pending.state
    state["review_plan"] = False  # the plan was decided; do not ask again in this turn
    blocks = [b for b in history[-1]["content"] if b.type == "tool_use"]
    if approved:
        results = _run_tools(blocks, ctx, state)
    else:
        message = REJECTED.format(note=f" ({note})" if note else "")
        for b in blocks:
            state["records"].append(ToolCallRecord(b.name, b.input, None, "rejected by user"))
        results = [_tool_result(b.id, {"error": message}) for b in blocks]
    history.append({"role": "user", "content": results})
    return _loop(history, ctx, client, state)


def _loop(history: list, ctx: ToolContext, client, state: dict) -> AgentResult:
    tools = tool_schemas()
    # Hard stop for a model that keeps calling tools past the limit.
    max_rounds = settings.MAX_TOOL_CALLS_PER_QUESTION + 2
    while state["rounds"] < max_rounds:
        state["rounds"] += 1
        response = create_message(client, system=SYSTEM_PROMPT, messages=history, tools=tools)
        # Keep the full content (text, thinking, tool_use blocks) for the next request.
        history.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "refusal":
            return _finish("The AI declined this request. Try rephrasing it as a business question.",
                           state, "refusal")
        if response.stop_reason == "max_tokens":
            return _finish(_text(response) + "\n\n_(The answer was cut off. Ask a narrower question.)_",
                           state, "max_tokens")
        if response.stop_reason == "pause_turn":
            continue
        if response.stop_reason != "tool_use":
            return _finish(_text(response), state, response.stop_reason)

        blocks = [b for b in response.content if b.type == "tool_use"]
        needs_approval = any(TOOLS.get(b.name) and TOOLS[b.name].requires_approval for b in blocks)
        if state["review_plan"] or needs_approval:
            steps = [PlanStep(b.id, b.name, dict(b.input)) for b in blocks]
            result = _finish(_text(response), state, "needs_approval")
            result.pending = PendingApproval("plan" if state["review_plan"] else "report", steps, state)
            return result

        history.append({"role": "user", "content": _run_tools(blocks, ctx, state)})

    return _finish("I could not finish this analysis within the tool-call limit. "
                   "Try splitting the question into smaller ones.", state, "tool_limit")


def _run_tools(blocks, ctx: ToolContext, state: dict) -> list[dict]:
    """Run every requested tool and return ALL results for one user message."""
    results = []
    for block in blocks:
        if len(state["records"]) >= settings.MAX_TOOL_CALLS_PER_QUESTION:
            output = {"error": "Tool call limit reached. Answer with the evidence you already have."}
        else:
            output = execute_tool(block.name, block.input, ctx)
            state["records"].append(ToolCallRecord(block.name, block.input, output.get("evidence_id"),
                                                   output.get("error")))
            if "result" in output and block.name == "generate_visualization":
                state["charts"].append(output["result"]["chart"])
            if "result" in output and block.name == "generate_business_report":
                state["reports"].append({**output["result"], "evidence_id": output["evidence_id"]})
        results.append(_tool_result(block.id, output))
    return results


def _tool_result(tool_use_id: str, output: dict) -> dict:
    return {"type": "tool_result", "tool_use_id": tool_use_id,
            "content": json.dumps(output, ensure_ascii=False), "is_error": "error" in output}


def _text(response) -> str:
    return "\n".join(b.text for b in response.content if b.type == "text").strip()


def _finish(answer: str, state: dict, stop_reason: str) -> AgentResult:
    return AgentResult(answer=answer or ("" if stop_reason == "needs_approval" else "(No answer.)"),
                       tool_calls=state["records"], charts=state["charts"], engine="claude",
                       stop_reason=stop_reason, report_drafts=state["reports"])
