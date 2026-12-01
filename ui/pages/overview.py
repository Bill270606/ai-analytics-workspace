"""Overview Dashboard: KPI strip with trends and period comparison, key highlights, charts.

Every number comes from core.analytics. The page only formats and draws it.
"""

import streamlit as st

from core.analytics import MissingColumnsError
from core.analytics.compare import compare_periods, complete_periods, kpi_series, series_frequency
from core.analytics.customers import top_customers
from core.analytics.highlights import key_highlights
from core.analytics.kpis import compute_kpis
from core.analytics.products import top_products
from core.analytics.profit import profit_by
from core.analytics.revenue import revenue_by
from core.analytics.trends import monthly_totals
from core.visualization import charts
from ui.components.dashboard import load_standard_data, money, pct, select_period
from ui.theme import card, card_title, highlight_list, kpi_strip, page_header

AI_PAGE = "ui/pages/ai_analyst.py"

page_header("Overview", "Key numbers and trends for the whole business.", eyebrow="Dashboard")
sel = select_period(load_standard_data(), key="overview")
df = sel.data


def ask_ai(question: str) -> None:
    """Open the AI Data Analyst with this question already asked."""
    st.session_state["pending_question"] = question
    st.switch_page(AI_PAGE)


def chart_card(title: str, build, question: str = "", subtitle: str = "") -> None:
    """One chart in a card, with an 'Ask AI' shortcut. A missing column shows a hint instead."""
    with card(title):
        head, action = st.columns([5, 1.25], vertical_alignment="center")
        with head:
            card_title(title, subtitle)
        if question and action.button("Ask AI", icon=":material/auto_awesome:", type="tertiary",
                                      key=f"ask_{title}", help=f'Ask the AI analyst: "{question}"'):
            ask_ai(question)
        try:
            st.plotly_chart(build(), width="stretch", config=charts.CONFIG)
        except MissingColumnsError as exc:
            st.caption(str(exc))


# ---------- KPI strip ----------
k = compute_kpis(df)
changes = compare_periods(df, sel.previous) if sel.previous is not None else None
# Daily, weekly or monthly points depending on how long the selected period is.
freq = series_frequency(df)
series, trimmed = complete_periods(kpi_series(df, freq), df, freq)
spark = (lambda column: series[column].tolist() if column in series else [])
if sel.previous is not None:
    vs = {"last 30 days": "vs prev. 30D", "last 90 days": "vs prev. 90D",
          "last 12 months": "vs prev. 12M"}.get(sel.label, "vs prev. period")
    vs_help = f"Compared with {sel.previous_start:%d %b %Y} – {sel.previous_end:%d %b %Y}, same filters."
else:
    vs, vs_help = "", "No full earlier period in the data to compare with."


def change(metric: str) -> dict:
    """Delta text, direction and footnote for one KPI."""
    value = changes[metric]["change_pct"] if changes else None
    if value is None:
        return {"delta": "", "trend": "", "foot": vs and "no earlier data" or sel.label.capitalize()}
    return {"delta": f"{abs(value):.1f}%", "trend": "up" if value >= 0 else "down", "foot": vs}


growth = k["revenue_growth_pct"]
items = [
    {"label": "Revenue", "value": money(k["total_revenue"]), "icon": "payments",
     "spark": spark("revenue"), "help": vs_help, **change("revenue")},
    {"label": "Profit", "value": money(k["total_profit"]), "icon": "account_balance_wallet",
     "spark": spark("profit"), "help": vs_help, **change("profit")}
    if k["total_profit"] is not None else
    {"label": "Profit", "value": "—", "icon": "account_balance_wallet", "foot": "No cost column",
     "help": "Map a cost column on the Data Management page to see profit."},
    {"label": "Orders", "value": f"{k['total_orders']:,}", "icon": "receipt_long",
     "spark": spark("orders"), "help": vs_help, **change("orders")},
    {"label": "Customers", "value": "—" if k["total_customers"] is None else f"{k['total_customers']:,}",
     "icon": "group", "spark": spark("customers"), "help": vs_help, **change("customers")},
    {"label": "Avg order value", "value": money(k["average_order_value"]), "icon": "shopping_cart",
     "spark": spark("aov"), "help": vs_help, **change("aov")},
    {"label": "Monthly growth", "value": pct(growth), "icon": "trending_up",
     "foot": k["growth_period"] or "not enough months",
     "help": "Revenue of the last complete month vs the month before. " + (k["growth_note"] or "")},
]
kpi_strip(items)

# ---------- Revenue trend + key highlights ----------
monthly = monthly_totals(df)
left, right = st.columns([2, 1])
with left:
    unit, date_format = {"D": ("Daily", "%d %b %Y"), "W": ("Weekly", "Week of %d %b %Y"),
                         "M": ("Monthly", "%b %Y")}[freq]
    chart_card("Revenue over time",
               lambda: charts.line_over_time(series, "period", "revenue", "Revenue", date_format=date_format),
               question="Why did revenue change last month?",
               subtitle=f"{unit} total, {sel.label}" + (" · partial periods left out" if trimmed else ""))
with right, card("highlights"):
    card_title("Key highlights", "Computed from the filtered data")
    facts = key_highlights(df)
    if facts:
        highlight_list(facts)
    else:
        st.caption("Not enough data for highlights yet.")

# ---------- Breakdowns ----------
left, right = st.columns(2)
with left:
    chart_card("Sales by category",
               lambda: charts.horizontal_bar(revenue_by(df, "category"), "category", "revenue", "Revenue"),
               question="Which category brings the most revenue?")
with right:
    chart_card("Sales by region",
               lambda: charts.horizontal_bar(revenue_by(df, "region"), "region", "revenue", "Revenue"),
               question="Which region performs best?")

left, right = st.columns(2)
with left:
    chart_card("Top 10 products", lambda: charts.horizontal_bar(top_products(df, 10), "product", "revenue",
                                                                "Revenue"),
               question="Break down revenue by product")
with right:
    if "profit" in monthly:
        chart_card("Profit margin by category",
                   lambda: charts.horizontal_bar(profit_by(df, "category"), "category", "margin_pct",
                                                 "Profit margin", value_format=".1f", suffix="%"),
                   question="Which products have the lowest profit margin?")
    else:
        chart_card("Top 10 customers",
                   lambda: charts.horizontal_bar(top_customers(df, 10), "customer_id", "revenue", "Revenue"),
                   question="Who are our most valuable customers?")

if "profit" in monthly:
    chart_card("Monthly revenue and profit",
               lambda: charts.grouped_bars_over_time(monthly, "month", {"revenue": "Revenue", "profit": "Profit"},
                                                     "Amount"),
               question="Why did revenue change last month?")
else:
    chart_card("Orders per month",
               lambda: charts.grouped_bars_over_time(monthly, "month", {"orders": "Orders"}, "Orders"))
