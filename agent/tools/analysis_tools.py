"""The 10 agent tools. Each is a thin wrapper around core.analytics.

Rules every tool follows:
- Read-only: tools never change data (except generate_business_report, which needs approval).
- Numbers come from core.analytics, the same functions the dashboard uses.
- Results are small JSON (max 50 rows) so the model gets aggregates, not raw company data.
"""

from datetime import date

import pandas as pd

from agent.tools.base import ToolContext, ToolInputError, table, to_jsonable
from core.analytics import MissingColumnsError
from core.analytics.anomalies import detect_revenue_anomalies, numeric_summary
from core.analytics.customers import top_customers
from core.analytics.filters import apply_filters
from core.analytics.kpis import compute_kpis, count_orders
from core.analytics.products import top_products
from core.analytics.profit import profit_by
from core.analytics.revenue import revenue_by
from core.analytics.trends import monthly_totals, revenue_over_time

TIME_FREQ = {"day": "D", "week": "W", "month": "M", "quarter": "Q"}
DIMENSIONS = ["region", "category", "product", "customer_id"]


# ---------- shared filter handling ----------

def _filtered(ctx: ToolContext, start_date: str | None = None, end_date: str | None = None,
              regions: list[str] | None = None, categories: list[str] | None = None) -> pd.DataFrame:
    def parse(text: str | None) -> date | None:
        if not text:
            return None
        try:
            return date.fromisoformat(text)
        except ValueError as exc:
            raise ToolInputError(f"Dates must look like 2025-01-31, got '{text}'.") from exc

    df = apply_filters(ctx.data, parse(start_date), parse(end_date), regions, categories)
    if df.empty:
        raise ToolInputError("No rows match these filters. Check the dates and names with inspect_dataset.")
    return df


def _filters_used(start_date=None, end_date=None, regions=None, categories=None) -> dict:
    return {k: v for k, v in {"start_date": start_date, "end_date": end_date,
                              "regions": regions, "categories": categories}.items() if v}


# ---------- 1. inspect_dataset ----------

def inspect_dataset(ctx: ToolContext) -> dict:
    """What data exists: columns, size, date range, distinct values of the main dimensions."""
    df = ctx.data
    info: dict = {
        "rows": len(df),
        "columns": {c: str(df[c].dtype) for c in df.columns},
        "missing_values": {c: int(n) for c, n in df.isna().sum().items() if n},
    }
    if "order_date" in df:
        info["date_range"] = {"first": df["order_date"].min(), "last": df["order_date"].max()}
    for dim in ("region", "category"):
        if dim in df:
            info[f"{dim}_values"] = sorted(df[dim].dropna().unique().tolist())[:30]
    for dim in ("product", "customer_id"):
        if dim in df:
            info[f"distinct_{dim}"] = int(df[dim].nunique())
    info["sample_rows"] = table(df, 3)["rows"]
    return to_jsonable(info)


# ---------- 2. calculate_statistics ----------

def calculate_statistics(ctx: ToolContext, column: str, group_by: str | None = None, **filters) -> dict:
    df = _filtered(ctx, **filters)
    return {"column": column, "group_by": group_by, "filters": _filters_used(**filters),
            "statistics": table(numeric_summary(df, column, group_by))}


# ---------- 3. analyze_revenue ----------

def analyze_revenue(ctx: ToolContext, group_by: str = "month", top_n: int = 20, **filters) -> dict:
    df = _filtered(ctx, **filters)
    result = {"group_by": group_by, "filters": _filters_used(**filters),
              "total_revenue": df["revenue"].sum(), "orders": count_orders(df)}
    if group_by in TIME_FREQ:
        series = revenue_over_time(df, TIME_FREQ[group_by])
        series["growth_pct"] = series["revenue"].pct_change() * 100
        result["by_period"] = table(series.tail(top_n))
    else:
        result["breakdown"] = table(revenue_by(df, group_by), top_n)
    return to_jsonable(result)


# ---------- 4. analyze_profit ----------

def analyze_profit(ctx: ToolContext, group_by: str = "category", top_n: int = 20, **filters) -> dict:
    df = _filtered(ctx, **filters)
    if "profit" not in df or df["profit"].isna().all():
        raise MissingColumnsError("This dataset has no profit or cost column, so profit cannot be analysed.")
    total_rev, total_profit = df["revenue"].sum(), df["profit"].sum()
    result = {"group_by": group_by, "filters": _filters_used(**filters), "total_profit": total_profit,
              "profit_margin_pct": 100 * total_profit / total_rev if total_rev else None}
    if group_by == "month":
        result["by_month"] = table(monthly_totals(df)[["month", "revenue", "profit", "margin_pct"]].tail(top_n))
    else:
        ranked = profit_by(df, group_by)
        result["highest_profit"] = table(ranked, top_n)
        result["lowest_margin"] = table(ranked.sort_values("margin_pct"), 5)
    return to_jsonable(result)


# ---------- 5. analyze_customers ----------

def analyze_customers(ctx: ToolContext, top_n: int = 10, **filters) -> dict:
    df = _filtered(ctx, **filters)
    top = top_customers(df, top_n)
    orders_per_customer = (df.dropna(subset=["customer_id"])
                             .groupby("customer_id")
                             .apply(count_orders, include_groups=False))
    return to_jsonable({
        "filters": _filters_used(**filters),
        "total_customers": int(df["customer_id"].nunique()),
        "repeat_customer_share_pct": 100 * float((orders_per_customer > 1).mean()),
        "average_revenue_per_customer": df["revenue"].sum() / max(df["customer_id"].nunique(), 1),
        f"top_{top_n}_share_of_revenue_pct": top["share_pct"].sum(),
        "top_customers": table(top),
    })


# ---------- 6. analyze_products ----------

def analyze_products(ctx: ToolContext, rank_by: str = "revenue", top_n: int = 10,
                     worst: bool = False, **filters) -> dict:
    df = _filtered(ctx, **filters)
    ranked = top_products(df, n=10_000, by=rank_by)
    if worst:
        ranked = ranked.iloc[::-1]
    return to_jsonable({"rank_by": rank_by, "order": "worst first" if worst else "best first",
                        "filters": _filters_used(**filters), "distinct_products": len(ranked),
                        "products": table(ranked, top_n)})


# ---------- 7. analyze_sales_trends ----------

def analyze_sales_trends(ctx: ToolContext, **filters) -> dict:
    """Monthly trend + what drove the change between the last two COMPLETE months."""
    df = _filtered(ctx, **filters)
    kpis = compute_kpis(df)
    monthly = monthly_totals(df)
    result = {"filters": _filters_used(**filters), "monthly": table(monthly.tail(24)),
              "last_complete_month_growth_pct": kpis["revenue_growth_pct"],
              "compared_months": kpis["growth_period"], "note": kpis["growth_note"]}

    if kpis["growth_period"]:
        current_label, previous_label = kpis["growth_period"].split(" vs ")
        months = df["order_date"].dt.strftime("%b %Y")
        drivers = {}
        for dim in ("region", "category", "product"):
            if dim not in df:
                continue
            cur = df[months == current_label].groupby(dim)["revenue"].sum()
            prev = df[months == previous_label].groupby(dim)["revenue"].sum()
            change = pd.DataFrame({"previous": prev, "current": cur}).fillna(0)
            change["change"] = change["current"] - change["previous"]
            drivers[dim] = table(change.sort_values("change").reset_index(), 10)
        result["change_drivers"] = drivers  # most negative change first
    return to_jsonable(result)


# ---------- 8. detect_anomalies ----------

def detect_anomalies(ctx: ToolContext, frequency: str = "day", method: str = "zscore",
                     threshold: float = 3.0, **filters) -> dict:
    df = _filtered(ctx, **filters)
    found = detect_revenue_anomalies(df, TIME_FREQ[frequency], method, threshold)
    return to_jsonable({"frequency": frequency, "method": method, "threshold": threshold,
                        "filters": _filters_used(**filters), "anomalies_found": len(found),
                        "anomalies": table(found.sort_values("score", key=abs, ascending=False), 20)})


# ---------- 9. generate_visualization ----------

CHART_TYPES = {"line", "bar"}


def generate_visualization(ctx: ToolContext, metric: str, group_by: str, chart_type: str = "bar",
                           title: str = "", top_n: int = 15, **filters) -> dict:
    """Return a chart SPEC (type + already-computed data). The UI draws it with Plotly."""
    df = _filtered(ctx, **filters)
    if group_by in TIME_FREQ:
        if metric == "revenue":
            data = revenue_over_time(df, TIME_FREQ[group_by]).rename(columns={"period": "x", "revenue": "y"})
        else:
            m = monthly_totals(df)
            if metric not in m:
                raise MissingColumnsError(f"'{metric}' is not available for this dataset.")
            data = m.rename(columns={"month": "x", metric: "y"})[["x", "y"]]
    else:
        source = profit_by(df, group_by) if metric in ("profit", "margin_pct") else revenue_by(df, group_by)
        data = source.rename(columns={group_by: "x", metric: "y"})[["x", "y"]].head(top_n)
    return to_jsonable({
        "chart": {"type": chart_type, "title": title or f"{metric} by {group_by}",
                  "x_label": group_by, "y_label": metric, "data": data.to_dict(orient="records")},
        "filters": _filters_used(**filters),
    })


# ---------- 10. generate_business_report ----------

def generate_business_report(ctx: ToolContext, title: str, focus: str = "overall", **filters) -> dict:
    """Assemble a DRAFT report from real numbers. Saving it requires user approval (Phase 8)."""
    df = _filtered(ctx, **filters)
    k = compute_kpis(df)
    sections = {"kpis": to_jsonable(k)}
    try:
        sections["top_categories"] = table(revenue_by(df, "category"), 5)
        sections["top_regions"] = table(revenue_by(df, "region"), 5)
    except MissingColumnsError:
        pass
    try:
        sections["weakest_margins"] = table(profit_by(df, "category").sort_values("margin_pct"), 3)
    except MissingColumnsError:
        pass
    anomalies = detect_revenue_anomalies(df, "M", "iqr")
    sections["unusual_months"] = table(anomalies, 5)
    return to_jsonable({"title": title, "focus": focus, "filters": _filters_used(**filters),
                        "status": "draft - needs user approval before saving", "sections": sections})
