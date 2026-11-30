"""One entry point for the UI: ask a question, approve or reject a plan, get an AgentResult.

It picks the engine (Claude if an API key is set, otherwise Demo), turns any failure
into a readable AgentError, and checks the numbers of every final answer.
"""

from agent import agent_engine
from agent.client import AgentError, create_client
from agent.demo_agent import resume_demo_agent, run_demo_agent
from agent.result import AgentResult, PendingApproval
from agent.runner import resume_agent, run_agent
from agent.tools.base import ToolContext
from agent.verify import verify_answer

MAX_QUESTION_CHARS = 2000


def ask(question: str, history: list, ctx: ToolContext, client=None, review_plan: bool = False) -> AgentResult:
    """Answer `question` about ctx.data. `history` is extended in place (Claude engine only).

    review_plan=True: stop before the first tool calls and return them for approval.
    """
    question = (question or "").strip()
    if not question:
        raise AgentError("Please type a question.")
    if len(question) > MAX_QUESTION_CHARS:
        raise AgentError(f"Questions are limited to {MAX_QUESTION_CHARS} characters.")
    if client is None and agent_engine() == "demo":
        return _checked(run_demo_agent(question, ctx, review_plan), ctx)
    drop_unfinished_turn(history)
    return _guarded(history, ctx, client, lambda c: run_agent(question, history, ctx, c, review_plan))


def resume(pending: PendingApproval, history: list, ctx: ToolContext, approved: bool,
           note: str = "", client=None) -> AgentResult:
    """Continue a paused turn after the user approved or rejected the plan."""
    if pending.state.get("engine") == "demo":
        return _checked(resume_demo_agent(pending, ctx, approved, note), ctx)
    return _guarded(history, ctx, client, lambda c: resume_agent(pending, history, ctx, c, approved, note))


def drop_unfinished_turn(history: list) -> None:
    """Remove a turn that stopped for approval and was never decided.

    The API requires every tool_use to be followed by its tool_result, so a paused
    turn cannot stay in the history if the user moves on to another question.
    """
    if history and history[-1]["role"] == "assistant" and any(
            getattr(b, "type", None) == "tool_use" for b in history[-1]["content"]):
        while history:
            message = history.pop()
            if message["role"] == "user" and isinstance(message["content"], str):
                break


def _guarded(history: list, ctx: ToolContext, client, run) -> AgentResult:
    """Run the Claude engine; on failure, leave the history valid and re-raise."""
    turn_start = len(history)
    try:
        result = run(client or create_client())
    except AgentError:
        # Drop the half-finished part so the next question starts from a valid history.
        del history[turn_start:]
        drop_unfinished_turn(history)
        raise
    return _checked(result, ctx)


def _checked(result: AgentResult, ctx: ToolContext) -> AgentResult:
    """Attach the number check to every final answer."""
    if result.pending is None:
        result.verification = verify_answer(result.answer, ctx.evidence)
    return result
