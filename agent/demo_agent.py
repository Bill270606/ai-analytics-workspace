"""Demo engine: works WITHOUT an API key.

It picks tools with simple keyword rules (English and Vietnamese) instead of Claude,
runs them through the same execute_tool() on the same data, and writes the answer
from templates. Every number shown still comes from a tool result with an evidence id.

It cannot reason or handle unusual questions like Claude can; it exists so the app is
fully usable for learning and demos. Add ANTHROPIC_API_KEY to switch to Claude.
"""

import unicodedata

from agent.result import AgentResult, PendingApproval, PlanStep, ToolCallRecord
from agent.tools.base import ToolContext
from agent.tools.registry import TOOLS, execute_tool


def _plain(text: str) -> str:
    """Lower-case and remove Vietnamese accents: 'Lợi nhuận' -> 'loi nhuan'."""
    text = unicodedata.normalize("NFKD", text.lower()).replace("đ", "d")
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _has(q: str, *words: str) -> bool:
    return any(w in q for w in words)


def plan_tools(question: str) -> list[tuple[str, dict]]:
    """Map a question to a list of (tool, input). Order matters: first match wins."""
    q = _plain(question)
    worst = _has(q, "lowest", "worst", "least", "thap nhat", "kem nhat", "it nhat")
    if _has(q, "report", "bao cao"):
        return [("generate_business_report", {"title": "Business report"})]
    if _has(q, "why", "decreas", "drop", "decline", "fell", "tai sao", "vi sao", "giam"):
        return [("analyze_sales_trends", {}),
                ("generate_visualization", {"metric": "revenue", "group_by": "month", "chart_type": "line"})]
    if _has(q, "risk", "rui ro"):
        return [("detect_anomalies", {"frequency": "month", "method": "iqr"}),
                ("analyze_customers", {"top_n": 10}),
                ("analyze_profit", {"group_by": "category"})]
    if _has(q, "recommend", "strateg", "suggest", "chien luoc", "de xuat", "khuyen nghi", "nen lam"):
        return [("analyze_sales_trends", {}),
                ("analyze_profit", {"group_by": "category"}),
                ("analyze_products", {"rank_by": "profit", "worst": True, "top_n": 5})]
    if _has(q, "customer", "client", "khach"):
        return [("analyze_customers", {"top_n": 10}),
                ("generate_visualization", {"metric": "revenue", "group_by": "customer_id", "top_n": 10})]
    if _has(q, "profit", "margin", "loi nhuan", "bien loi"):
        dim = "product" if _has(q, "product", "san pham") else "category"
        return [("analyze_profit", {"group_by": dim}),
                ("generate_visualization", {"metric": "profit", "group_by": dim})]
    if _has(q, "product", "san pham", "item", "mat hang"):
        return [("analyze_products", {"rank_by": "revenue", "worst": worst}),
                ("generate_visualization", {"metric": "revenue", "group_by": "product"})]
    if _has(q, "region", "area", "vung", "khu vuc", "mien"):
        return [("analyze_revenue", {"group_by": "region"}),
                ("generate_visualization", {"metric": "revenue", "group_by": "region"})]
    if _has(q, "category", "danh muc", "nganh hang"):
        return [("analyze_revenue", {"group_by": "category"}),
                ("generate_visualization", {"metric": "revenue", "group_by": "category"})]
    if _has(q, "anomal", "unusual", "outlier", "bat thuong"):
        return [("detect_anomalies", {"frequency": "week", "method": "iqr"})]
    return [("inspect_dataset", {}), ("analyze_revenue", {"group_by": "month", "top_n": 6})]


def without_profit(plan: list[tuple[str, dict]]) -> list[tuple[str, dict]]:
    """Swap profit analyses for revenue ones, for datasets that have no cost/profit column."""
    swapped = []
    for name, tool_input in plan:
        tool_input = dict(tool_input)
        if name == "analyze_profit":
            name = "analyze_revenue"
        if tool_input.get("rank_by") == "profit":
            tool_input["rank_by"] = "revenue"
        if tool_input.get("metric") in ("profit", "margin_pct"):
            tool_input["metric"] = "revenue"
        if (name, tool_input) not in swapped:
            swapped.append((name, tool_input))
    return swapped


def run_demo_agent(question: str, ctx: ToolContext, review_plan: bool = False) -> AgentResult:
    """Plan the tools, then either run them or pause for the user's approval."""
    plan = plan_tools(question)
    if "profit" not in ctx.data.columns:
        plan = without_profit(plan)
    steps = [PlanStep(f"demo_{i}", name, tool_input) for i, (name, tool_input) in enumerate(plan)]
    needs_approval = any(TOOLS[s.name].requires_approval for s in steps)
    if review_plan or needs_approval:
        pending = PendingApproval("plan" if review_plan else "report", steps, {"engine": "demo", "question": question})
        return AgentResult(answer="", engine="demo", stop_reason="needs_approval", pending=pending)
    return _execute(question, steps, ctx)


def resume_demo_agent(pending: PendingApproval, ctx: ToolContext, approved: bool, note: str = "") -> AgentResult:
    if approved:
        return _execute(pending.state["question"], pending.steps, ctx)
    records = [ToolCallRecord(s.name, s.input, None, "rejected by user") for s in pending.steps]
    answer = "You rejected the plan, so no analysis was run." + (f" Your note: _{note}_" if note else "")
    return AgentResult(answer=answer + " Try rephrasing the question.", tool_calls=records, engine="demo")


def _execute(question: str, steps: list[PlanStep], ctx: ToolContext) -> AgentResult:
    records, charts, parts, reports = [], [], [], []
    worst = _has(_plain(question), "lowest", "worst", "least", "thap nhat", "kem nhat", "it nhat")
    for step in steps:
        name, tool_input = step.name, step.input
        out = execute_tool(name, tool_input, ctx)
        records.append(ToolCallRecord(name, tool_input, out.get("evidence_id"), out.get("error")))
        if "error" in out:
            parts.append(f"- Could not run `{name}`: {out['error']}")
            continue
        if name == "generate_visualization":
            charts.append(out["result"]["chart"])
            continue
        if name == "generate_business_report":
            reports.append({**out["result"], "evidence_id": out["evidence_id"]})
        parts.append(FORMATTERS[name](out["result"], f"[{out['evidence_id']}]", worst))

    if "profit" not in ctx.data.columns and _has(_plain(question), "profit", "margin", "loi nhuan", "bien loi"):
        parts.insert(0, "**Note:** this dataset has no cost or profit column, so profit cannot be measured. "
                        "Showing revenue instead. Map a cost column on the Data Management page to analyse profit.")
    answer = "\n\n".join(p for p in parts if p) or "I could not find an analysis for that question."
    answer += ("\n\n_Demo mode: tools were picked by keyword rules and the text is a template filled "
               "with the tool results. Add an Anthropic API key to get Claude's reasoning and recommendations._")
    return AgentResult(answer=answer, tool_calls=records, charts=charts, engine="demo", report_drafts=reports)


# ---------- templates: one per tool, numbers only from the result ----------

def n(x) -> str:
    return "n/a" if x is None else f"{x:,.2f}" if isinstance(x, float) else f"{x:,}"


def _rows(result: dict, key: str) -> list[dict]:
    return result.get(key, {}).get("rows", [])


def fmt_inspect(r, ev, _):
    d = r.get("date_range", {})
    return (f"**Dataset:** {n(r['rows'])} rows from {d.get('first')} to {d.get('last')}, "
            f"columns: {', '.join(r['columns'])} {ev}.")


def fmt_revenue(r, ev, worst):
    lines = [f"**Total revenue:** {n(r['total_revenue'])} from {n(r['orders'])} orders {ev}."]
    rows = _rows(r, "breakdown")
    if rows:
        key = r["group_by"]
        ranked = rows[::-1] if worst else rows
        label = "Lowest" if worst else "Highest"
        top = ranked[0]
        lines.append(f"- {label}: **{top[key]}** with {n(top['revenue'])} ({top['share_pct']}% of revenue) {ev}")
        lines += [f"- {row[key]}: {n(row['revenue'])} ({row['share_pct']}%)" for row in ranked[1:5]]
    for row in _rows(r, "by_period")[-6:]:
        lines.append(f"- {row['period']}: {n(row['revenue'])}"
                     + (f" ({row['growth_pct']:+.1f}% vs previous)" if row.get("growth_pct") is not None else ""))
    return "\n".join(lines)


def fmt_profit(r, ev, _):
    lines = [f"**Total profit:** {n(r['total_profit'])}, margin {r['profit_margin_pct']}% {ev}."]
    key = r["group_by"]
    for row in _rows(r, "highest_profit")[:5]:
        lines.append(f"- {row[key]}: profit {n(row['profit'])}, margin {row['margin_pct']}%")
    low = _rows(r, "lowest_margin")
    if low:
        lines.append(f"- Lowest margin: **{low[0][key]}** at {low[0]['margin_pct']}% {ev}")
    return "\n".join(lines)


def fmt_customers(r, ev, _):
    top = _rows(r, "top_customers")
    share_key = next((k for k in r if k.startswith("top_") and k.endswith("_pct")), None)
    lines = [f"**Customers:** {n(r['total_customers'])}; {r['repeat_customer_share_pct']}% bought more than once; "
             f"average revenue per customer {n(r['average_revenue_per_customer'])} {ev}."]
    if share_key:
        lines.append(f"- The top {len(top)} customers bring {r[share_key]}% of revenue {ev}")
    lines += [f"- {row['customer_id']}: {n(row['revenue'])} ({row['share_pct']}%, {row['orders']} orders)"
              for row in top[:5]]
    return "\n".join(lines)


def fmt_products(r, ev, _):
    rows = _rows(r, "products")
    lines = [f"**Products ranked by {r['rank_by']} ({r['order']})** out of {r['distinct_products']} {ev}:"]
    for row in rows[:5]:
        extra = f", margin {row['margin_pct']}%" if row.get("margin_pct") is not None else ""
        lines.append(f"- {row['product']}: revenue {n(row.get('revenue'))}, profit {n(row.get('profit'))}{extra}")
    return "\n".join(lines)


def fmt_trends(r, ev, _):
    if not r.get("compared_months"):
        return f"Not enough complete months to compare {ev}."
    lines = [f"**{r['compared_months']}:** revenue changed {r['last_complete_month_growth_pct']:+.1f}% {ev}."]
    if r.get("note"):
        lines.append(f"_{r['note']}_")
    for dim, label in (("region", "Regions"), ("category", "Categories"), ("product", "Products")):
        rows = r.get("change_drivers", {}).get(dim, {}).get("rows", [])
        if rows:
            down, up = rows[0], rows[-1]
            lines.append(f"- {label}: biggest fall **{down[dim]}** ({n(down['change'])}), "
                         f"biggest rise **{up[dim]}** ({n(up['change'])}) {ev}")
    return "\n".join(lines)


def fmt_anomalies(r, ev, _):
    rows = _rows(r, "anomalies")
    if not rows:
        return f"**No unusual {r['frequency']}s** found with the {r['method']} method {ev}."
    lines = [f"**{r['anomalies_found']} unusual {r['frequency']}(s)** ({r['method']}) {ev}:"]
    lines += [f"- {row['period']}: revenue {n(row['revenue'])} vs typical {n(row['expected'])} ({row['direction']})"
              for row in rows[:5]]
    return "\n".join(lines)


def fmt_report(r, ev, _):
    """A full draft report, built only from the sections of the report tool's result."""
    sec, k = r["sections"], r["sections"]["kpis"]
    lines = [f"## {r['title']}", "", "### Key figures",
             f"- Revenue {n(k['total_revenue'])}, profit {n(k['total_profit'])} "
             f"(margin {k['profit_margin_pct']}%) {ev}",
             f"- {n(k['total_orders'])} orders from {n(k['total_customers'])} customers, "
             f"average order value {n(k['average_order_value'])} {ev}"]
    if k.get("revenue_growth_pct") is not None:
        lines.append(f"- {k['growth_period']}: revenue {k['revenue_growth_pct']:+.2f}% {ev}")
    for key, title, dim in (("top_categories", "Revenue by category", "category"),
                            ("top_regions", "Revenue by region", "region")):
        rows = _rows(sec, key)
        if rows:
            lines += ["", f"### {title}"]
            lines += [f"- {row[dim]}: {n(row['revenue'])} ({row['share_pct']}%) {ev}" for row in rows]
    rows = _rows(sec, "weakest_margins")
    if rows:
        lines += ["", "### Weakest margins"]
        lines += [f"- {row['category']}: margin {row['margin_pct']}% {ev}" for row in rows]
    rows = _rows(sec, "unusual_months")
    lines += ["", "### Unusual months"]
    lines += ([f"- {row['period']}: {n(row['revenue'])} ({row['direction']}) {ev}" for row in rows]
              or [f"- None found {ev}"])
    return "\n".join(lines)


def fmt_stats(r, ev, _):
    return f"**Statistics for {r['column']}** {ev}: " + str(_rows(r, "statistics")[:3])


FORMATTERS = {
    "inspect_dataset": fmt_inspect, "analyze_revenue": fmt_revenue, "analyze_profit": fmt_profit,
    "analyze_customers": fmt_customers, "analyze_products": fmt_products,
    "analyze_sales_trends": fmt_trends, "detect_anomalies": fmt_anomalies,
    "generate_business_report": fmt_report, "calculate_statistics": fmt_stats,
}
