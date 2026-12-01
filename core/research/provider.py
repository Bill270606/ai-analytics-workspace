"""Fetch public company data from Yahoo Finance (via the free yfinance library).

Everything returned is normalized into plain Python / Pandas objects, so the rest of
the app never touches yfinance directly and tests can use fake data.

Safety:
- Symbols are validated before any network call (letters, digits and . - ^ = only).
- Every network or parsing problem becomes CompanyDataError with a readable message.
- The data is public market data, so it can be cached and shared between users.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
import pandas as pd

SYMBOL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.\-^=]{0,19}$")
SAMPLE_SYMBOL = "DEMO"   # a built-in, clearly labeled sample company (works offline)

# Normalized column -> Yahoo row names to try, first match wins.
INCOME_ROWS = {
    "revenue": ["Total Revenue", "Operating Revenue"],
    "gross_profit": ["Gross Profit"],
    "operating_income": ["Operating Income", "EBIT"],
    "net_income": ["Net Income", "Net Income Common Stockholders"],
}
BALANCE_ROWS = {
    "total_assets": ["Total Assets"],
    "total_liabilities": ["Total Liabilities Net Minority Interest", "Total Liabilities"],
    "equity": ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"],
    "total_debt": ["Total Debt"],
    "cash": ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"],
}
CASHFLOW_ROWS = {
    "operating_cash_flow": ["Operating Cash Flow"],
    "free_cash_flow": ["Free Cash Flow"],
}
PROFILE_KEYS = {
    "name": ["longName", "shortName"], "sector": ["sector"], "industry": ["industry"],
    "country": ["country"], "website": ["website"], "employees": ["fullTimeEmployees"],
    "currency": ["financialCurrency", "currency"], "price_currency": ["currency"],
    "market_cap": ["marketCap"], "exchange": ["fullExchangeName", "exchange"],
    "summary": ["longBusinessSummary"],
}


class CompanyDataError(RuntimeError):
    """The company data could not be loaded. The message is safe to show in the UI."""


@dataclass
class CompanyData:
    symbol: str
    profile: dict                 # name, sector, industry, country, currency, market_cap, ...
    prices: pd.DataFrame          # date, close, volume (daily, adjusted)
    annual: pd.DataFrame          # one row per fiscal year: revenue, net_income, equity, ...
    source: str = "Yahoo Finance"
    fetched_at: str = field(default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    is_sample: bool = False


def clean_symbol(symbol: str) -> str:
    symbol = (symbol or "").strip().upper()
    if not SYMBOL.match(symbol):
        raise CompanyDataError("Enter a ticker like AAPL, MSFT or FPT.VN (letters, digits and dots only).")
    return symbol


# ---------- normalization (pure, tested with fake Yahoo-shaped frames) ----------

def _pick_rows(statement: pd.DataFrame | None, rows: dict) -> pd.DataFrame:
    """Yahoo statement (rows = line items, columns = period end dates) -> years x our columns."""
    if statement is None or statement.empty:
        return pd.DataFrame()
    out = {}
    for name, candidates in rows.items():
        for label in candidates:
            if label in statement.index:
                out[name] = pd.to_numeric(statement.loc[label], errors="coerce")
                break
    if not out:
        return pd.DataFrame()
    frame = pd.DataFrame(out)
    frame.index = pd.to_datetime(frame.index)
    return frame


def normalize_statements(income: pd.DataFrame | None, balance: pd.DataFrame | None,
                         cashflow: pd.DataFrame | None) -> pd.DataFrame:
    """One row per fiscal year (oldest first) with every line item we could find."""
    parts = [p for p in (_pick_rows(income, INCOME_ROWS), _pick_rows(balance, BALANCE_ROWS),
                         _pick_rows(cashflow, CASHFLOW_ROWS)) if not p.empty]
    if not parts:
        return pd.DataFrame()
    annual = pd.concat(parts, axis=1).sort_index()
    annual = annual[~annual.index.duplicated()]
    annual = annual.dropna(how="all")
    annual.insert(0, "year", annual.index.year)
    annual.index.name = "period_end"
    return annual.reset_index()


def normalize_prices(history: pd.DataFrame | None) -> pd.DataFrame:
    if history is None or history.empty or "Close" not in history:
        return pd.DataFrame(columns=["date", "close", "volume"])
    dates = pd.to_datetime(history.index)
    if getattr(dates, "tz", None) is not None:
        dates = dates.tz_localize(None)
    out = pd.DataFrame({"date": dates.normalize(), "close": history["Close"].to_numpy(dtype=float),
                        "volume": history["Volume"].to_numpy(dtype=float) if "Volume" in history else np.nan})
    return out.dropna(subset=["close"]).reset_index(drop=True)


def normalize_profile(info: dict | None, symbol: str) -> dict:
    info = info or {}
    profile = {}
    for key, candidates in PROFILE_KEYS.items():
        profile[key] = next((info[c] for c in candidates if info.get(c) not in (None, "")), None)
    profile["name"] = profile["name"] or symbol
    return profile


# ---------- network (yfinance) ----------

def _yf():
    try:
        import yfinance
    except ImportError as exc:  # pragma: no cover - listed in requirements.txt
        raise CompanyDataError("The yfinance package is not installed.") from exc
    return yfinance


def search_companies(query: str, limit: int = 8) -> list[dict]:
    """Listed companies matching a name or ticker: [{symbol, name, exchange, type}]."""
    query = (query or "").strip()
    if not query:
        return []
    if len(query) > 60:
        raise CompanyDataError("Search text is too long.")
    if query.upper() == SAMPLE_SYMBOL:
        return [{"symbol": SAMPLE_SYMBOL, "name": "Demo Company (sample data)", "exchange": "Sample",
                 "type": "Sample"}]
    try:
        quotes = _yf().Search(query, max_results=limit, news_count=0, lists_count=0, recommended=0,
                              raise_errors=True).quotes
    except Exception as exc:
        raise CompanyDataError("Yahoo Finance search is not available right now. "
                               "Try again in a minute, or type the exact ticker.") from exc
    out = []
    for q in quotes:
        if q.get("quoteType") not in ("EQUITY", None) or not q.get("symbol"):
            continue
        out.append({"symbol": q["symbol"], "name": q.get("longname") or q.get("shortname") or q["symbol"],
                    "exchange": q.get("exchDisp") or q.get("exchange") or "", "type": q.get("typeDisp", "Equity")})
    return out[:limit]


def fetch_company(symbol: str, years_of_prices: int = 5) -> CompanyData:
    """Profile, daily prices and annual statements for one ticker."""
    symbol = clean_symbol(symbol)
    if symbol == SAMPLE_SYMBOL:
        return sample_company()
    try:
        ticker = _yf().Ticker(symbol)
        history = ticker.history(period=f"{years_of_prices}y", interval="1d", auto_adjust=True)
    except Exception as exc:
        raise CompanyDataError("Yahoo Finance did not answer (it may be busy). Try again in a minute.") from exc
    prices = normalize_prices(history)
    if prices.empty:
        raise CompanyDataError(f"No market data for '{symbol}'. Only listed companies have public data; "
                               "check the ticker (Vietnamese stocks end in .VN, e.g. FPT.VN).")
    # Profile and statements are optional: some exchanges have prices but few financials.
    def safe(getter):
        try:
            return getter()
        except Exception:
            return None
    info = safe(lambda: ticker.info)
    annual = normalize_statements(safe(lambda: ticker.income_stmt), safe(lambda: ticker.balance_sheet),
                                  safe(lambda: ticker.cash_flow))
    return CompanyData(symbol=symbol, profile=normalize_profile(info, symbol), prices=prices, annual=annual)


# ---------- built-in sample (offline demos and tests) ----------

def sample_company() -> CompanyData:
    """A made-up company with realistic shapes, labeled as sample data everywhere it shows."""
    rng = np.random.default_rng(7)
    dates = pd.bdate_range(end=pd.Timestamp("2026-11-27"), periods=5 * 252)
    steps = rng.normal(0.0005, 0.016, len(dates))
    close = 40 * np.exp(np.cumsum(steps))
    prices = pd.DataFrame({"date": dates, "close": close.round(2), "volume": rng.integers(8e5, 3e6, len(dates))})
    years = pd.to_datetime(["2022-12-31", "2023-12-31", "2024-12-31", "2025-12-31"])
    annual = pd.DataFrame({
        "period_end": years, "year": years.year,
        "revenue": [820e6, 905e6, 1010e6, 1094e6], "gross_profit": [295e6, 330e6, 381e6, 417e6],
        "operating_income": [98e6, 112e6, 136e6, 151e6], "net_income": [71e6, 80e6, 99e6, 108e6],
        "total_assets": [1210e6, 1302e6, 1415e6, 1530e6], "total_liabilities": [690e6, 731e6, 772e6, 805e6],
        "equity": [520e6, 571e6, 643e6, 725e6], "total_debt": [310e6, 322e6, 298e6, 281e6],
        "cash": [140e6, 151e6, 188e6, 214e6], "operating_cash_flow": [118e6, 131e6, 160e6, 176e6],
        "free_cash_flow": [62e6, 71e6, 94e6, 105e6],
    })
    profile = {"name": "Demo Company (sample data)", "sector": "Technology", "industry": "Software",
               "country": "Vietnam", "website": None, "employees": 4200, "currency": "USD",
               "price_currency": "USD", "market_cap": float(close[-1] * 45e6), "exchange": "Sample",
               "summary": "A made-up company used to show how Company Research works without internet access. "
                          "None of these numbers describe a real business."}
    return CompanyData(symbol=SAMPLE_SYMBOL, profile=profile, prices=prices, annual=annual,
                       source="Built-in sample", is_sample=True)
