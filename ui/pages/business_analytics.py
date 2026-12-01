"""Business Analytics: deeper breakdowns with sortable tables next to each chart."""

import streamlit as st

from core.analytics import MissingColumnsError
from core.analytics.compare import complete_periods
from core.analytics.customers import top_customers
from core.analytics.products import top_products
from core.analytics.profit import profit_by
from core.analytics.revenue import revenue_by
from core.analytics.trends import monthly_totals, revenue_over_time
from core.visualization import charts
from ui.components.dashboard import filter_bar, load_standard_data
from ui.theme import card, page_header

page_header("Business Analytics",
            "Break revenue, profit, customers and products down in detail.",
            eyebrow="Dashboard")
df = filter_bar(load_standard_data(), key="analytics")

DIMENSION_LABELS = {"region": "Region", "category": "Category", "product": "Product"}
# Column titles and number formats for every table on this page.
COLUMNS = {
    "region": "Region", "category": "Category", "product": "Product", "customer_id": "Customer",
    "revenue": st.column_config.NumberColumn("Revenue", format="%,.2f"),
    "profit": st.column_config.NumberColumn("Profit", format="%,.2f"),
    "quantity": st.column_config.NumberColumn("Quantity", format="%,d"),
    "orders": "Orders", "rows": "Order lines",
    "share_pct": st.column_config.NumberColumn("Share of revenue", format="%.1f%%"),
    "cumulative_share_pct": st.column_config.NumberColumn("Cumulative share", format="%.1f%%"),
    "margin_pct": st.column_config.NumberColumn("Margin", format="%.1f%%"),
    "revenue_growth_pct": st.column_config.NumberColumn("Growth vs prev. month", format="%+.1f%%"),
    "month": st.column_config.DateColumn("Month", format="MMM YYYY"),
}


def show(builder) -> None:
    """Run a block; turn a missing-column error into a hint."""
    try:
        with card(builder.__name__):
            builder()
    except MissingColumnsError as exc:
        st.info(str(exc))


tab_rev, tab_profit, tab_cust, tab_prod, tab_month = st.tabs(
    ["Revenue", "Profit", "Customers", "Products", "Monthly table"])

with tab_rev:
    def revenue_tab():
        freq = st.segmented_control("Granularity", ["Week", "Month", "Quarter"], default="Month",
                                    key="rev_freq")
        code = {"Week": "W", "Month": "M", "Quarter": "Q"}[freq or "Month"]
        # A half-covered first or last period would look like a fake dip, so it is left out.
        series, trimmed = complete_periods(revenue_over_time(df, code), df, code)
        date_format = {"W": "Week of %d %b %Y", "M": "%b %Y", "Q": "Q%q %Y"}[code]
        st.plotly_chart(charts.line_over_time(series, "period", "revenue", date_format=date_format),
                        width="stretch", config=charts.CONFIG)
        if trimmed:
            st.caption("Periods the data only partly covers are left out of this line.")
        dim = st.selectbox("Break down by", list(DIMENSION_LABELS), format_func=DIMENSION_LABELS.get,
                           key="rev_dim")
        table = revenue_by(df, dim)
        left, right = st.columns([3, 2])
        left.plotly_chart(charts.horizontal_bar(table.head(15), dim, "revenue", "Revenue"),
                          width="stretch", config=charts.CONFIG)
        right.dataframe(table, hide_index=True, width="stretch",
                        column_config=COLUMNS)
    show(revenue_tab)

with tab_profit:
    def profit_tab():
        dim = st.selectbox("Break down by", list(DIMENSION_LABELS), format_func=DIMENSION_LABELS.get,
                           key="profit_dim")
        table = profit_by(df, dim)
        left, right = st.columns([3, 2])
        left.plotly_chart(charts.horizontal_bar(table.head(15), dim, "margin_pct", "Profit margin",
                                                value_format=".1f", suffix="%"),
                          width="stretch", config=charts.CONFIG)
        right.dataframe(table, hide_index=True, width="stretch",
                        column_config=COLUMNS)
    show(profit_tab)

with tab_cust:
    def customers_tab():
        n = st.slider("Number of customers", 5, 50, 10, key="cust_n")
        table = top_customers(df, n)
        top = table.iloc[-1]["cumulative_share_pct"]
        st.caption(f"The top {len(table)} customers bring {top:.1f}% of revenue in the selected period.")
        left, right = st.columns([3, 2])
        left.plotly_chart(charts.horizontal_bar(table, "customer_id", "revenue", "Revenue"),
                          width="stretch", config=charts.CONFIG)
        right.dataframe(table, hide_index=True, width="stretch",
                        column_config=COLUMNS)
    show(customers_tab)

with tab_prod:
    def products_tab():
        by = st.segmented_control("Rank by", ["revenue", "profit", "quantity"], default="revenue",
                                  key="prod_by")
        table = top_products(df, 15, by=by or "revenue")
        left, right = st.columns([3, 2])
        left.plotly_chart(charts.horizontal_bar(table, "product", by or "revenue", (by or "revenue").title()),
                          width="stretch", config=charts.CONFIG)
        right.dataframe(table, hide_index=True, width="stretch",
                        column_config=COLUMNS)
    show(products_tab)

with tab_month:
    def monthly_tab():
        st.dataframe(monthly_totals(df), hide_index=True, width="stretch",
                     column_config=COLUMNS)
    show(monthly_tab)
