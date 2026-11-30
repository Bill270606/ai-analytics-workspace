"""Overview Dashboard: six KPIs and the key charts, with filters."""

import streamlit as st

from core.analytics import MissingColumnsError
from core.analytics.kpis import compute_kpis
from core.analytics.products import top_products
from core.analytics.profit import profit_by
from core.analytics.revenue import revenue_by
from core.analytics.trends import monthly_totals
from core.visualization import charts
from ui.components.dashboard import filter_bar, load_standard_data, money, pct
from ui.theme import page_header

page_header("Overview Dashboard", "KPIs and key charts for the whole business.")
df = filter_bar(load_standard_data(), key="overview")


def chart_or_hint(title: str, build) -> None:
    """Draw one chart card; if the data lacks a column, explain instead of crashing."""
    with st.container(border=True):
        st.markdown(f"**{title}**")
        try:
            st.plotly_chart(build(), width="stretch", config={"displaylogo": False})
        except MissingColumnsError as exc:
            st.caption(str(exc))


# ---------- KPI cards ----------
k = compute_kpis(df)
row1, row2 = st.columns(3), st.columns(3)
cards = [*row1, *row2]
cards[0].metric("Total revenue", money(k["total_revenue"]), border=True)
cards[1].metric("Total profit", money(k["total_profit"]), border=True,
                delta=None if k["profit_margin_pct"] is None else f"{k['profit_margin_pct']:.1f}% margin",
                delta_color="off")
cards[2].metric("Total orders", f"{k['total_orders']:,}", border=True)
cards[3].metric("Total customers", "—" if k["total_customers"] is None else f"{k['total_customers']:,}",
                border=True)
cards[4].metric("Avg order value", money(k["average_order_value"]), border=True)
cards[5].metric("Revenue growth", pct(k["revenue_growth_pct"]), border=True,
                delta=k["growth_period"], delta_color="off",
                help="Last complete month vs the month before. " + (k["growth_note"] or ""))

# ---------- Charts ----------
monthly = monthly_totals(df)

left, right = st.columns(2)
with left:
    chart_or_hint("Revenue over time",
                  lambda: charts.line_over_time(monthly, "month", "revenue", "Revenue"))
with right:
    # Without a cost column there is no profit; say so instead of a misleading title.
    title = ("Monthly performance: revenue and profit" if "profit" in monthly
             else "Monthly revenue (add a cost column to see profit)")
    chart_or_hint(title,
                  lambda: charts.grouped_bars_over_time(
                      monthly, "month",
                      {"revenue": "Revenue", **({"profit": "Profit"} if "profit" in monthly else {})},
                      "Amount"))

left, right = st.columns(2)
with left:
    chart_or_hint("Sales by product category",
                  lambda: charts.horizontal_bar(revenue_by(df, "category"), "category", "revenue", "Revenue"))
with right:
    chart_or_hint("Sales by region",
                  lambda: charts.horizontal_bar(revenue_by(df, "region"), "region", "revenue", "Revenue"))

left, right = st.columns(2)
with left:
    chart_or_hint("Top 10 products by revenue",
                  lambda: charts.horizontal_bar(top_products(df, 10), "product", "revenue", "Revenue"))
with right:
    chart_or_hint("Profit margin by category",
                  lambda: charts.horizontal_bar(profit_by(df, "category"), "category", "margin_pct",
                                                "Profit margin", value_format=".1f", suffix="%"))
