"""Period comparison, KPI sparkline series and key highlights, checked by hand."""

from datetime import date

import pandas as pd
import pytest

from core.analytics.compare import change_pct, compare_periods, kpi_series, previous_window
from core.analytics.filters import apply_filters
from core.analytics.highlights import key_highlights


@pytest.fixture
def sales() -> pd.DataFrame:
    # Jan: 400 revenue (orders o1, o2). Feb: 600 (o3, o4).
    return pd.DataFrame({
        "order_id":    ["o1", "o1", "o2", "o3", "o4"],
        "order_date":  pd.to_datetime(["2025-01-05", "2025-01-05", "2025-01-20", "2025-02-10", "2025-02-28"]),
        "customer_id": ["c1", "c1", "c2", "c1", "c3"],
        "product":     ["A", "B", "A", "C", "B"],
        "category":    ["X", "Y", "X", "X", "Y"],
        "region":      ["North", "North", "South", "South", "North"],
        "revenue":     [100.0, 0.0, 300.0, 500.0, 100.0],
        "profit":      [40.0, 0.0, 60.0, 100.0, 50.0],
    })


def test_previous_window_has_same_length():
    assert previous_window(date(2025, 2, 1), date(2025, 2, 28)) == (date(2025, 1, 4), date(2025, 1, 31))


def test_change_pct_refuses_missing_or_zero_base():
    assert change_pct(150, 100) == 50
    assert change_pct(50, -100) == 150          # moving from a loss to a profit is an increase
    assert change_pct(10, 0) is None and change_pct(None, 5) is None and change_pct(5, None) is None


def test_compare_periods_matches_hand_calculation(sales):
    feb = apply_filters(sales, date(2025, 2, 1), date(2025, 2, 28))
    prev_start, prev_end = previous_window(date(2025, 2, 1), date(2025, 2, 28))
    before = apply_filters(sales, prev_start, prev_end)     # 4-31 Jan: o1 (100) and o2 (300)
    result = compare_periods(feb, before)
    assert result["revenue"] == {"current": 600, "previous": 400, "change_pct": pytest.approx(50)}
    assert result["orders"]["change_pct"] == 0                # 2 orders each
    assert result["profit"]["change_pct"] == pytest.approx(50)  # 150 vs 100


def test_compare_periods_without_earlier_data(sales):
    result = compare_periods(sales, sales.iloc[0:0])
    assert all(v["change_pct"] is None for v in result.values())


def test_kpi_series_monthly(sales):
    series = kpi_series(sales, "M")
    assert series["revenue"].tolist() == [400, 600]
    assert series["orders"].tolist() == [2, 2]
    assert series["aov"].tolist() == [200, 300]
    assert series["customers"].tolist() == [2, 2]


def test_key_highlights_state_correct_numbers(sales):
    found = {h["title"]: h for h in key_highlights(sales)}
    assert found["Strongest region"]["values"]["share_pct"] == pytest.approx(80)   # South 800 of 1000
    assert "South" in found["Strongest region"]["text"]
    assert found["Best seller"]["values"]["revenue"] == 500                         # C
    assert "Feb 2025" in found["Best month"]["text"]
    assert found["Lowest margin"]["values"]["margin_pct"] == pytest.approx(200 / 900 * 100)  # X: 200 of 900
    assert found["Lowest margin"]["text"].startswith("X ")
    assert "Customer concentration" not in found                                    # only 3 customers


def test_key_highlights_skip_missing_columns(sales):
    titles = [h["title"] for h in key_highlights(sales[["order_date", "revenue"]])]
    assert titles == ["Best month"]


def test_complete_periods_drops_partial_edges(sales):
    from core.analytics.compare import complete_periods
    weekly = kpi_series(sales, "W")
    trimmed, changed = complete_periods(weekly, sales, "W")
    # 5 Jan 2025 is a Sunday: its week started 30 Dec, before the data -> dropped.
    # 28 Feb 2025 is a Friday: its week ends 2 Mar, after the data -> dropped.
    assert changed and len(trimmed) == len(weekly) - 2
    monthly, changed = complete_periods(kpi_series(sales, "M"), sales, "M")
    assert not changed and len(monthly) == 2   # Jan starts on the 5th but trimming would leave 1 point


def test_rfm_segments_follow_the_rules():
    from core.analytics.rfm import segment
    assert segment(5, 5, 5) == "Champions"
    assert segment(1, 4, 5) == "At risk"
    assert segment(2, 1, 1) == "Hibernating"
    assert segment(3, 4, 2) == "Loyal"
    assert segment(5, 1, 1) == "New"
    assert segment(3, 3, 3) == "Potential"


def test_rfm_table_hand_calculation(sales):
    from core.analytics.rfm import rfm_table, segment_summary
    rfm = rfm_table(sales).set_index("customer_id")
    # Data ends 28 Feb. c1: orders o1 (5 Jan) and o3 (10 Feb) -> 2 orders, 600 revenue, 18 days ago.
    assert rfm.loc["c1", "orders"] == 2 and rfm.loc["c1", "revenue"] == 600
    assert rfm.loc["c1", "recency_days"] == 18
    assert rfm.loc["c3", "recency_days"] == 0 and rfm.loc["c3", "r"] == 5   # most recent buyer
    summary = segment_summary(rfm_table(sales))
    assert summary["customers"].sum() == 3
    assert summary["share_pct"].sum() == pytest.approx(100)


def test_revenue_grid_sums_match(sales):
    from core.analytics.rfm import revenue_grid
    grid = revenue_grid(sales, "region")
    assert list(grid.columns) == ["South", "North"]              # South 800 > North 200
    assert grid.loc[pd.Timestamp("2025-01-01"), "South"] == 300
    assert grid.to_numpy().sum() == 1000


def test_3d_charts_build(sales):
    from core.analytics.rfm import SEGMENTS, revenue_grid, rfm_table
    from core.visualization import charts
    fig = charts.customers_3d(rfm_table(sales), SEGMENTS)
    assert sum(len(t.x) for t in fig.data) == 3                       # one dot per customer
    surface = charts.revenue_surface(revenue_grid(sales, "region"), "Region")
    assert surface.data[0].z.shape == (2, 2)                          # 2 regions x 2 months
