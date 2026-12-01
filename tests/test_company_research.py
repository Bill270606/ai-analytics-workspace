"""Company Research: normalizing Yahoo-shaped data, ratios, evidence and analysis.

No network: Yahoo Finance is replaced by small fake frames shaped like yfinance output.
"""

import pandas as pd
import pytest

from agent.verify import verify_answer
from core.research import provider
from core.research.analysis import build_evidence, claude_analysis, demo_analysis
from core.research.metrics import company_metrics, price_metrics
from core.research.provider import CompanyData, CompanyDataError, clean_symbol, normalize_statements

YEARS = pd.to_datetime(["2024-12-31", "2023-12-31"])   # Yahoo lists the newest year first


def statement(rows: dict) -> pd.DataFrame:
    return pd.DataFrame(rows, index=YEARS).T


INCOME = statement({"Total Revenue": [1200.0, 1000.0], "Gross Profit": [480.0, 380.0],
                    "Operating Income": [240.0, 150.0], "Net Income": [180.0, 100.0]})
BALANCE = statement({"Total Assets": [2000.0, 1800.0], "Stockholders Equity": [900.0, 800.0],
                     "Total Debt": [450.0, 500.0], "Total Liabilities Net Minority Interest": [1100.0, 1000.0]})
CASHFLOW = statement({"Free Cash Flow": [150.0, 90.0], "Operating Cash Flow": [200.0, 130.0]})


@pytest.fixture
def company() -> CompanyData:
    dates = pd.bdate_range("2024-01-01", "2025-12-31")
    prices = pd.DataFrame({"date": dates, "close": 100.0, "volume": 1.0})
    prices.loc[prices["date"] >= "2025-06-02", "close"] = 120.0      # +20% over the last year
    profile = provider.normalize_profile({"longName": "Test Co", "marketCap": 3600.0, "financialCurrency": "USD",
                                          "currency": "USD", "sector": "Tech", "country": "Vietnam"}, "TEST")
    return CompanyData("TEST", profile, prices, normalize_statements(INCOME, BALANCE, CASHFLOW))


def test_clean_symbol_validates_input():
    assert clean_symbol(" fpt.vn ") == "FPT.VN"
    for bad in ["", "AAPL; rm -rf", "../etc", "A" * 30, "<script>"]:
        with pytest.raises(CompanyDataError):
            clean_symbol(bad)


def test_normalize_statements_orders_years_and_picks_rows(company):
    annual = company.annual
    assert annual["year"].tolist() == [2023, 2024]
    assert annual["revenue"].tolist() == [1000, 1200]
    assert annual["equity"].tolist() == [800, 900]
    assert "cash" not in annual                                     # missing rows are simply absent


def test_company_metrics_hand_calculation(company):
    m = company_metrics(company.annual, company.profile)
    assert m["revenue_growth_pct"] == 20.0                           # 1200 vs 1000
    assert m["gross_margin_pct"] == 40.0 and m["net_margin_pct"] == 15.0
    assert m["roe_pct"] == 20.0                                      # 180 / 900
    assert m["debt_to_equity"] == 0.5                                # 450 / 900
    assert m["pe_ratio"] == 20.0                                     # 3600 / 180
    assert m["revenue_cagr_pct"] == 20.0


def test_pe_is_not_computed_for_a_loss(company):
    annual = company.annual.copy()
    annual.loc[annual.index[-1], "net_income"] = -50.0
    assert company_metrics(annual, company.profile)["pe_ratio"] is None


def test_price_metrics(company):
    s = price_metrics(company.prices)
    assert s["last_close"] == 120 and s["return_1y_pct"] == 20.0
    assert s["low_52w"] == 100 and s["high_52w"] == 120
    assert s["max_drawdown_1y_pct"] == 0.0


def test_demo_analysis_numbers_all_verified(company):
    evidence = build_evidence(company)
    text = demo_analysis(company, evidence)
    check = verify_answer(text, evidence)
    assert check.ok and check.checked >= 8
    assert "[E4]" in text and "Not investment advice" in text


def test_sample_company_analysis_is_verified_and_labeled():
    data = provider.fetch_company("demo")
    assert data.is_sample and "sample" in data.profile["name"].lower()
    evidence = build_evidence(data)
    assert verify_answer(demo_analysis(data, evidence), evidence).ok


def test_fetch_maps_network_errors(monkeypatch):
    class Broken:
        def Ticker(self, symbol):
            raise ConnectionError("blocked")
    monkeypatch.setattr(provider, "_yf", lambda: Broken())
    with pytest.raises(CompanyDataError, match="did not answer"):
        provider.fetch_company("AAPL")


def test_fetch_unknown_ticker_explains(monkeypatch):
    class Empty:
        def Ticker(self, symbol):
            return type("T", (), {"history": lambda self, **k: pd.DataFrame()})()
    monkeypatch.setattr(provider, "_yf", lambda: Empty())
    with pytest.raises(CompanyDataError, match="Only listed companies"):
        provider.fetch_company("NOPE")


def test_fetch_survives_missing_statements(monkeypatch):
    history = pd.DataFrame({"Close": [10.0, 11.0], "Volume": [5, 6]},
                           index=pd.DatetimeIndex(["2025-01-02", "2025-01-03"], tz="Asia/Ho_Chi_Minh"))

    class Ticker:
        def history(self, **kwargs):
            return history

        @property
        def info(self):
            raise ValueError("no info")
        income_stmt = balance_sheet = cash_flow = pd.DataFrame()

    monkeypatch.setattr(provider, "_yf", lambda: type("Y", (), {"Ticker": lambda self, s: Ticker()})())
    data = provider.fetch_company("FPT.VN")
    assert data.annual.empty and data.prices["close"].tolist() == [10, 11]
    assert data.profile["name"] == "FPT.VN"
    assert data.prices["date"].dt.tz is None


def test_claude_analysis_sends_only_evidence(company):
    sent = {}

    class Messages:
        def create(self, **kwargs):
            sent.update(kwargs)
            block = type("B", (), {"type": "text", "text": "Revenue grew 20.0% [E4]. Not investment advice."})()
            return type("R", (), {"content": [block]})()

    client = type("C", (), {"beta": type("Beta", (), {"messages": Messages()})()})()
    evidence = build_evidence(company)
    answer = claude_analysis(evidence, "How is growth?", client)
    assert verify_answer(answer, evidence).ok
    assert "tools" not in sent                                     # plain call, no tools
    assert "Question: How is growth?" in sent["messages"][0]["content"]
