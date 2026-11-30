"""Phase 5 checks: KPI and breakdown numbers on a tiny dataset we can verify by hand."""

import pandas as pd
import pytest

from core.analytics import MissingColumnsError
from core.analytics.customers import top_customers
from core.analytics.filters import apply_filters
from core.analytics.kpis import compute_kpis, revenue_growth
from core.analytics.products import top_products
from core.analytics.profit import profit_by
from core.analytics.revenue import revenue_by
from core.analytics.trends import monthly_totals


@pytest.fixture
def sales() -> pd.DataFrame:
    # Jan: 100 + 300 = 400 revenue. Feb: 500 + 100 = 600. Feb ends on the 28th -> complete.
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


def test_kpis_match_hand_calculation(sales):
    k = compute_kpis(sales)
    assert k["total_revenue"] == 1000
    assert k["total_profit"] == 250
    assert k["profit_margin_pct"] == 25
    assert k["total_orders"] == 4            # o1 has two lines but is one order
    assert k["total_customers"] == 3
    assert k["average_order_value"] == 250
    assert k["revenue_growth_pct"] == pytest.approx(50)   # 600 vs 400
    assert k["growth_period"] == "Feb 2025 vs Jan 2025"


def test_partial_last_month_is_excluded(sales):
    extra = pd.DataFrame({"order_id": ["o5"], "order_date": pd.to_datetime(["2025-03-03"]),
                          "customer_id": ["c1"], "product": ["A"], "category": ["X"],
                          "region": ["North"], "revenue": [10.0], "profit": [1.0]})
    growth = revenue_growth(pd.concat([sales, extra], ignore_index=True))
    assert growth["growth_period"] == "Feb 2025 vs Jan 2025"
    assert "incomplete" in growth["growth_note"]


def test_monthly_totals(sales):
    m = monthly_totals(sales)
    assert m["revenue"].tolist() == [400, 600]
    assert m["orders"].tolist() == [2, 2]
    assert m["margin_pct"].tolist() == [25, 25]


def test_breakdowns(sales):
    assert revenue_by(sales, "region").iloc[0].to_dict() == {
        "region": "South", "revenue": 800.0, "rows": 2, "share_pct": 80.0}
    p = profit_by(sales, "category").set_index("category")
    assert p.loc["Y", "margin_pct"] == 50
    assert top_products(sales, 1)["product"].tolist() == ["C"]   # C = 500 > A = 400
    c = top_customers(sales, 2)
    assert c["customer_id"].tolist() == ["c1", "c2"] and c.loc[0, "orders"] == 2


def test_filters(sales):
    north = apply_filters(sales, regions=["North"])
    assert north["revenue"].sum() == 200
    jan = apply_filters(sales, start=pd.Timestamp("2025-01-01").date(), end=pd.Timestamp("2025-01-31").date())
    assert len(jan) == 3


def test_missing_profit_is_reported_not_invented(sales):
    no_profit = sales.drop(columns=["profit"])
    assert compute_kpis(no_profit)["total_profit"] is None
    with pytest.raises(MissingColumnsError):
        profit_by(no_profit, "region")
