"""Call the agent tools by hand, exactly as Claude will in Phase 7. Run from the project root:

    python scripts/try_tools.py

It loads the sample dataset, maps its columns, and prints what a few tools return.
No API key needed: this is plain Python.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.tools.base import ToolContext  # noqa: E402
from agent.tools.registry import execute_tool  # noqa: E402
from core.data import loader, schema  # noqa: E402

sample = Path(__file__).resolve().parent.parent / "sample_data" / "company_a_sales.csv"
raw = loader.read_table(sample.read_bytes(), ".csv")
data = schema.apply_mapping(raw, schema.suggest_mapping(list(raw.columns)))
ctx = ToolContext(data=data, company_id=0, dataset_id=0)

calls = [
    ("inspect_dataset", {}),
    ("analyze_sales_trends", {}),
    ("analyze_revenue", {"group_by": "salary"}),   # invalid on purpose: shows the error path
]
for name, tool_input in calls:
    print(f"\n=== {name}({tool_input}) ===")
    print(json.dumps(execute_tool(name, tool_input, ctx), indent=2, ensure_ascii=False)[:1500])
