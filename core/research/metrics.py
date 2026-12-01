"""Ratios for Company Research, computed only from the fetched data (pure Pandas).

A ratio is None when its inputs are missing or would make it meaningless
(for example a margin on zero revenue, or P/E with a loss).
"""

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def _ratio(a, b, scale: float = 100.0):
    if a is None or b is None or pd.isna(a) or pd.isna(b) or b == 0:
        return None
    return float(scale * a / b)


def _round(value, digits: int = 2):
    return None if value is None or pd.isna(value) else round(float(value), digits)


def price_metrics(prices: pd.DataFrame) -> dict:
    """Last close, 1-year return, 52-week range, volatility and worst drawdown (1 year)."""
    if prices.empty:
        return {}
    data = prices.sort_values("date")
    last = data.iloc[-1]
    year_ago = data[data["date"] <= last["date"] - pd.DateOffset(years=1)]
    window = data[data["date"] > last["date"] - pd.DateOffset(years=1)]
    returns = window["close"].pct_change().dropna()
    running_max = window["close"].cummax()
    drawdown = (window["close"] / running_max - 1).min() * 100 if len(window) else None
    return {
        "last_close": _round(last["close"]),
        "last_date": last["date"].strftime("%Y-%m-%d"),
        "return_1y_pct": _round(_ratio(last["close"] - year_ago.iloc[-1]["close"], year_ago.iloc[-1]["close"]), 1)
        if len(year_ago) else None,
        "high_52w": _round(window["close"].max()),
        "low_52w": _round(window["close"].min()),
        "volatility_1y_pct": _round(returns.std() * np.sqrt(TRADING_DAYS) * 100, 1) if len(returns) > 20 else None,
        "max_drawdown_1y_pct": _round(drawdown, 1),
    }


def annual_ratios(annual: pd.DataFrame) -> pd.DataFrame:
    """Per fiscal year: revenue growth and the margins, ROE, debt/equity, FCF margin."""
    if annual.empty:
        return annual
    out = annual.copy()
    get = (lambda c: out[c] if c in out else pd.Series(np.nan, index=out.index))
    revenue = get("revenue")
    out["revenue_growth_pct"] = revenue.pct_change(fill_method=None) * 100
    for name, column in (("gross_margin_pct", "gross_profit"), ("operating_margin_pct", "operating_income"),
                         ("net_margin_pct", "net_income"), ("fcf_margin_pct", "free_cash_flow")):
        out[name] = (100 * get(column) / revenue.where(revenue != 0))
    equity = get("equity").where(get("equity") > 0)
    out["roe_pct"] = 100 * get("net_income") / equity
    out["debt_to_equity"] = get("total_debt") / equity
    return out


def company_metrics(annual: pd.DataFrame, profile: dict) -> dict:
    """Latest-year snapshot plus multi-year growth and valuation (rounded for display)."""
    if annual.empty or "revenue" not in annual or annual["revenue"].dropna().empty:
        return {}
    ratios = annual_ratios(annual).dropna(subset=["revenue"])
    latest, first = ratios.iloc[-1], ratios.iloc[0]
    years = int(latest["year"] - first["year"])
    cagr = None
    if years >= 1 and first["revenue"] > 0 and latest["revenue"] > 0:
        cagr = ((latest["revenue"] / first["revenue"]) ** (1 / years) - 1) * 100
    net_income = latest.get("net_income")
    market_cap = profile.get("market_cap")
    pe = _ratio(market_cap, net_income, 1.0) if net_income is not None and net_income > 0 else None
    pick = (lambda key, digits=1: _round(latest.get(key), digits))
    return {
        "fiscal_year": int(latest["year"]), "first_year": int(first["year"]),
        "revenue": pick("revenue", 0), "net_income": pick("net_income", 0),
        "free_cash_flow": pick("free_cash_flow", 0),
        "revenue_growth_pct": pick("revenue_growth_pct"), "revenue_cagr_pct": _round(cagr, 1),
        "gross_margin_pct": pick("gross_margin_pct"), "operating_margin_pct": pick("operating_margin_pct"),
        "net_margin_pct": pick("net_margin_pct"), "fcf_margin_pct": pick("fcf_margin_pct"),
        "roe_pct": pick("roe_pct"), "debt_to_equity": pick("debt_to_equity", 2),
        "market_cap": _round(market_cap, 0), "pe_ratio": _round(pe, 1),
    }
