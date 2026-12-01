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
from ui.theme import card, card_title, kpi_card, page_header

page_header("Overview",
            "Key numbers and trends for the whole business.",
            eyebrow="Dashboard")
df = filter_bar(load_standard_data(), key="overview")


def chart_or_hint(title: str, build, subtitle: str = "") -> None:
    """Draw one chart card; if the data lacks a column, explain instead of crashing."""
    with card(title):
        card_title(title, subtitle)
        try:
            st.plotly_chart(build(), width="stretch", config={"displaylogo": False})
        except MissingColumnsError as exc:
            st.caption(str(exc))


# ---------- KPI cards ----------
k = compute_kpis(df)
growth = k["revenue_growth_pct"]
dates = df["order_date"].dropna() if "order_date" in df else df.iloc[0:0, 0]
period = f"{dates.min():%b %Y} – {dates.max():%b %Y}" if len(dates) else ""
row1, row2 = st.columns(3), st.columns(3)
kpi_card(row1[0], "Total revenue", money(k["total_revenue"]), "payments",
         note=period)
kpi_card(row1[1], "Total profit", money(k["total_profit"]), "account_balance_wallet",
         note="no cost column" if k["profit_margin_pct"] is None else f"{k['profit_margin_pct']:.1f}% margin")
kpi_card(row1[2], "Total orders", f"{k['total_orders']:,}", "receipt_long")
kpi_card(row2[0], "Total customers", "—" if k["total_customers"] is None else f"{k['total_customers']:,}",
         "groups")
kpi_card(row2[1], "Avg order value", money(k["average_order_value"]), "shopping_cart")
kpi_card(row2[2], "Revenue growth", pct(growth), "trending_up",
         note=k["growth_period"] or "not enough months",
         trend="" if growth is None else ("up" if growth >= 0 else "down"),
         help_text="Last complete month vs the month before. " + (k["growth_note"] or ""))
st.write("")

# ---------- Charts ----------
monthly = monthly_totals(df)

left, right = st.columns(2)
with left:
    chart_or_hint("Revenue over time",
                  lambda: charts.line_over_time(monthly, "month", "revenue", "Revenue"),
                  subtitle="Monthly total")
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
