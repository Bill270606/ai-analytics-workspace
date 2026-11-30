"""One entry point for the UI: ask a question, get an AgentResult.

It picks the engine (Claude if an API key is set, otherwise Demo) and turns any
failure into a readable AgentError, so the page never shows a raw stack trace.
"""

from agent import agent_engine
from agent.client import AgentError, create_client
from agent.demo_agent import run_demo_agent
from agent.result import AgentResult
from agent.runner import run_agent
from agent.tools.base import ToolContext

MAX_QUESTION_CHARS = 2000


def ask(question: str, history: list, ctx: ToolContext, client=None) -> AgentResult:
    """Answer `question` about ctx.data. `history` is extended in place (Claude engine only)."""
    question = (question or "").strip()
    if not question:
        raise AgentError("Please type a question.")
    if len(question) > MAX_QUESTION_CHARS:
        raise AgentError(f"Questions are limited to {MAX_QUESTION_CHARS} characters.")
    if client is None and agent_engine() == "demo":
        return run_demo_agent(question, ctx)
    turn_start = len(history)
    try:
        return run_agent(question, history, ctx, client or create_client())
    except AgentError:
        # Drop the half-finished turn so the next question starts from a valid history.
        del history[turn_start:]
        raise
