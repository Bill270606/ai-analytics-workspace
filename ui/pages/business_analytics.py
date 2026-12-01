"""Business Analytics: deeper breakdowns with sortable tables next to each chart."""

import streamlit as st

from core.analytics import MissingColumnsError
from core.analytics.compare import complete_periods
from core.analytics.customers import top_customers
from core.analytics.products import top_products
from core.analytics.profit import profit_by
from core.analytics.revenue import revenue_by
from core.analytics.rfm import SEGMENTS, revenue_grid, rfm_table, segment_summary
from core.analytics.trends import monthly_totals, revenue_over_time
from core.visualization import charts
from ui.components.dashboard import filter_bar, load_standard_data
from ui.theme import card, card_title, page_header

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


tab_rev, tab_profit, tab_cust, tab_prod, tab_3d, tab_month = st.tabs(
    ["Revenue", "Profit", "Customers", "Products", "3D Explorer", "Monthly table"])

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

with tab_3d:
    st.caption("Drag to rotate, scroll to zoom, double-click to reset. Hover a point for its exact numbers.")

    def customer_map_3d():
        card_title("Customer map (RFM)",
                   "Each dot is a customer: days since last order, number of orders, total revenue")
        rfm = rfm_table(df)
        left, right = st.columns([3, 2])
        left.plotly_chart(charts.customers_3d(rfm, SEGMENTS), width="stretch", config=charts.CONFIG)
        with right:
            summary = segment_summary(rfm)
            st.dataframe(summary[["segment", "customers", "share_pct", "avg_orders", "avg_recency_days",
                                  "meaning"]], hide_index=True, width="stretch",
                         column_config={**COLUMNS, "segment": "Segment", "customers": "Customers",
                                        "avg_orders": st.column_config.NumberColumn("Avg orders", format="%.1f"),
                                        "avg_recency_days": st.column_config.NumberColumn(
                                            "Avg days since order", format="%.0f"),
                                        "meaning": st.column_config.TextColumn("What it means", width="large")})
            st.caption("Scores 1-5 rank customers against each other within the selected period; "
                       "recency is counted from the last date in the data.")
            st.download_button("Download customer segments", rfm.to_csv(index=False).encode("utf-8"),
                               file_name="customer_segments.csv", mime="text/csv",
                               icon=":material/download:", key="rfm_csv")
    show(customer_map_3d)

    def revenue_surface_3d():
        card_title("Revenue surface", "Monthly revenue for each region or category; peaks are strong months. "
                   "Months the data only partly covers are left out.")
        dim = st.segmented_control("Across", ["region", "category"], default="region",
                                   format_func=DIMENSION_LABELS.get, key="surface_dim") or "region"
        grid = revenue_grid(df, dim)
        if len(grid) < 2 or grid.shape[1] < 2:
            st.info("A surface needs at least two months and two values to draw. Pick a longer period.")
            return
        st.plotly_chart(charts.revenue_surface(grid, DIMENSION_LABELS[dim]), width="stretch",
                        config=charts.CONFIG)
    show(revenue_surface_3d)

with tab_month:
    def monthly_tab():
        st.dataframe(monthly_totals(df), hide_index=True, width="stretch",
                     column_config=COLUMNS)
    show(monthly_tab)
