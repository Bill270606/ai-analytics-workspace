"""What one agent turn returns to the UI, whichever engine produced it."""

from dataclasses import dataclass, field


@dataclass
class ToolCallRecord:
    name: str
    input: dict
    evidence_id: str | None = None   # None when the call failed
    error: str | None = None


@dataclass
class AgentResult:
    answer: str
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    charts: list[dict] = field(default_factory=list)   # chart specs from generate_visualization
    engine: str = "claude"                             # "claude" or "demo"
    stop_reason: str = "end_turn"
