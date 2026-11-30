"""AI Data Analyst Agent.

Two engines share the same tools and the same result type:
- "claude": Claude chooses tools and writes the answer (needs ANTHROPIC_API_KEY).
- "demo":   keyword rules choose tools, templates write the answer (no key needed).
"""

from config import settings


def agent_engine() -> str:
    return "claude" if settings.has_anthropic_api_key() else "demo"
