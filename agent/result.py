"""What one agent turn returns to the UI, whichever engine produced it."""

from dataclasses import dataclass, field


@dataclass
class ToolCallRecord:
    name: str
    input: dict
    evidence_id: str | None = None   # None when the call failed or was rejected
    error: str | None = None


@dataclass
class PlanStep:
    """One tool call the agent wants to make, shown to the user for approval."""
    tool_use_id: str
    name: str
    input: dict


@dataclass
class PendingApproval:
    """The agent stopped and waits for the user.

    kind:  "plan"   = the user asked to review tool calls before they run
           "report" = the agent wants to run a tool marked requires_approval
    state: everything needed to continue the same turn after the decision.
    """
    kind: str
    steps: list[PlanStep]
    state: dict = field(default_factory=dict)


@dataclass
class AgentResult:
    answer: str
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    charts: list[dict] = field(default_factory=list)   # chart specs from generate_visualization
    engine: str = "claude"                             # "claude" or "demo"
    stop_reason: str = "end_turn"                      # "needs_approval" when pending is set
    pending: PendingApproval | None = None
    report_drafts: list[dict] = field(default_factory=list)  # results of generate_business_report
    verification: object | None = None  # agent.verify.Verification, set by agent.service
