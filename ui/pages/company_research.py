"""Company Research: look up a listed company by name or ticker and analyze its public data.

Data: Yahoo Finance (free, no key), cached for 30 minutes and shared between users
because it is public. Nothing here touches the user's own uploaded datasets.
"""

import html

import pandas as pd
import streamlit as st

from agent import agent_engine
from agent.client import AgentError, create_client
from agent.verify import verify_answer
from core.research.analysis import build_evidence, claude_analysis, demo_analysis, short
from core.research.metrics import annual_ratios, company_metrics, price_metrics
from core.research.provider import SAMPLE_SYMBOL, CompanyDataError, fetch_company, search_companies
from core.visualization import charts
from db import repositories as repo
from db.connection import get_connection
from ui.state import company_id, current_user
from ui.theme import card, card_title, kpi_strip, page_header

EXAMPLES = ["AAPL", "MSFT", "NVDA", "FPT.VN", "VNM.VN", "VCB.VN", SAMPLE_SYMBOL]

page_header("Company Research",
            "Look up any listed company by name or ticker and get an evidence-based analysis.",
            eyebrow="AI")


@st.cache_data(ttl=3600, show_spinner=False)
def cached_search(query: str) -> list[dict]:
    return search_companies(query)


@st.cache_data(ttl=1800, show_spinner=False)
def cached_company(symbol: str):
    return fetch_company(symbol)


def choose(symbol: str) -> None:
    st.session_state["research_symbol"] = symbol
    st.session_state.pop("research_results", None)


# ---------- search ----------
with st.form("research_search", border=True):
    c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
    query = c1.text_input("Company name or ticker", placeholder="e.g. Apple, Vinamilk, FPT.VN, MSFT",
                          max_chars=60)
    submitted = c2.form_submit_button("Search", icon=":material/search:", type="primary", width="stretch")
with st.container(key="chips_research", horizontal=True, horizontal_alignment="left", gap="small",
                  vertical_alignment="center"):
    st.markdown('<span class="aw-card-sub">Try:</span>', unsafe_allow_html=True, width="content")
    for symbol in EXAMPLES:
        if st.button(symbol if symbol != SAMPLE_SYMBOL else "DEMO (sample)", key=f"ex_{symbol}"):
            choose(symbol)
            st.rerun()
st.caption("Listed companies only (private companies publish no market data). "
           "Vietnamese stocks end in **.VN**, e.g. FPT.VN. Data: Yahoo Finance, may be delayed.")

if submitted and query.strip():
    try:
        with st.spinner("Searching..."):
            st.session_state["research_results"] = cached_search(query.strip())
        if not st.session_state["research_results"]:
            # Nothing found by name: maybe it is already a ticker, so try it directly.
            choose(query.strip().upper())
    except CompanyDataError as exc:
        st.warning(str(exc), icon=":material/cloud_off:")
        st.session_state.pop("research_results", None)

results = st.session_state.get("research_results")
if results:
    with card("research_results"):
        card_title("Search results", "Pick a company")
        for r in results:
            label = f"**{r['symbol']}** · {r['name']}" + (f" · {r['exchange']}" if r["exchange"] else "")
            left, right = st.columns([6, 1], vertical_alignment="center")
            left.markdown(label)
            if right.button("Open", key=f"open_{r['symbol']}", width="stretch"):
                choose(r["symbol"])
                st.rerun()

symbol = st.session_state.get("research_symbol")
if not symbol:
    st.markdown('<div class="aw-empty"><div class="aw-empty-icon"><span class="material-symbols-rounded">'
                'travel_explore</span></div><h3>Research any listed company</h3>'
                '<p>Search by name or ticker to see its stock, financial statements, key ratios '
                'and an AI analysis that cites every number.</p></div>', unsafe_allow_html=True)
    st.stop()

# ---------- load ----------
try:
    with st.spinner(f"Loading {symbol} from Yahoo Finance..."):
        data = cached_company(symbol)
except CompanyDataError as exc:
    st.warning(str(exc), icon=":material/cloud_off:")
    st.stop()

if st.session_state.get("research_logged") != symbol:   # one audit entry per company opened
    user = current_user()
    with get_connection() as conn:
        repo.log_action(conn, company_id(), user["id"] if user else None, "company_research", symbol)
    st.session_state["research_logged"] = symbol

p = data.profile
cur = p.get("currency") or ""
price_cur = p.get("price_currency") or ""
if data.is_sample:
    st.info("**Sample data.** Demo Company is made up, to show how this page works without internet access. "
            "Search a real ticker for real data.", icon=":material/science:")

# ---------- profile ----------
with card("research_profile"):
    meta = " · ".join(html.escape(str(x)) for x in (data.symbol, p.get("exchange"), p.get("sector"),
                                                    p.get("industry"), p.get("country")) if x)
    st.markdown(f'<div class="aw-card-title" style="font-size:1.25rem">{html.escape(p["name"])}</div>'
                f'<div class="aw-card-sub">{meta}</div>', unsafe_allow_html=True)
    facts = []
    if p.get("employees"):
        facts.append(f"{int(p['employees']):,} employees")
    if p.get("website"):
        facts.append(html.escape(str(p["website"])))
    facts.append(f"Source: {html.escape(data.source)}, {html.escape(data.fetched_at)}")
    st.caption(" · ".join(facts))
    if p.get("summary"):
        with st.expander("About the company"):
            st.text(str(p["summary"])[:2500])   # plain text: never render outside HTML/markdown

# ---------- KPIs ----------
stock = price_metrics(data.prices)
fin = company_metrics(data.annual, p)
weekly = data.prices.set_index("date")["close"].resample("W").last().dropna()
ret = stock.get("return_1y_pct")
kpi_strip([
    {"label": "Last price", "value": f"{stock['last_close']:,.2f}", "icon": "show_chart",
     "foot": f"{price_cur} · {stock['last_date']}", "spark": weekly.tail(52).tolist()},
    {"label": "1-year return", "value": "—" if ret is None else f"{ret:+.1f}%", "icon": "trending_up",
     "trend": "" if ret is None else ("up" if ret >= 0 else "down"),
     "delta": "" if ret is None else ("gain" if ret >= 0 else "loss"),
     "foot": f"52w {stock['low_52w']:,.2f}–{stock['high_52w']:,.2f}"},
    {"label": "Market cap", "value": short(p.get("market_cap")) if p.get("market_cap") else "—",
     "icon": "account_balance", "foot": price_cur or "not available"},
    {"label": "Revenue", "value": short(fin["revenue"]) if fin else "—", "icon": "payments",
     "delta": "" if not fin or fin["revenue_growth_pct"] is None else f"{abs(fin['revenue_growth_pct']):.1f}%",
     "trend": "" if not fin or fin["revenue_growth_pct"] is None else
     ("up" if fin["revenue_growth_pct"] >= 0 else "down"),
     "foot": f"FY{fin['fiscal_year']} {cur}" if fin else "no statements"},
    {"label": "Net margin", "value": "—" if not fin or fin["net_margin_pct"] is None else f"{fin['net_margin_pct']:.1f}%",
     "icon": "percent", "foot": f"ROE {fin['roe_pct']:.1f}%" if fin and fin["roe_pct"] is not None else ""},
    {"label": "Debt / equity", "value": "—" if not fin or fin["debt_to_equity"] is None else f"{fin['debt_to_equity']:.2f}",
     "icon": "balance", "foot": f"P/E {fin['pe_ratio']:.1f}" if fin and fin["pe_ratio"] else ""},
])

# ---------- AI analysis ----------
with card("research_ai"):
    card_title("AI analysis", "Every number cites its evidence and is checked")
    engine = agent_engine()
    question = ""
    if engine == "claude":
        question = st.text_input("Your question (optional)", placeholder="e.g. Is the debt level a concern?",
                                 max_chars=500, key="research_question")
    if st.button("Analyze " + data.symbol, icon=":material/auto_awesome:", type="primary", width="stretch"):
        evidence = build_evidence(data)
        try:
            with st.spinner("Analyzing..."):
                text = (claude_analysis(evidence, question, create_client()) if engine == "claude"
                        else demo_analysis(data, evidence))
            st.session_state[f"research_answer_{data.symbol}"] = (text, evidence)
        except AgentError as exc:
            st.error(str(exc))
    saved = st.session_state.get(f"research_answer_{data.symbol}")
    if saved:
        text, evidence = saved
        st.markdown(text)
        check = verify_answer(text, evidence)
        if check.ok:
            st.caption(f":green[:material/verified: All {check.checked} numbers match the evidence.]")
        else:
            st.warning("Check before using: numbers not found in the evidence: "
                       + ", ".join(check.unverified[:8] + check.unknown_citations), icon=":material/report:")
        with st.expander(f"Evidence ({len(evidence)} items)", icon=":material/fact_check:"):
            for eid, item in evidence.items():
                st.markdown(f"**[{eid}]** `{item['tool']}`")
                st.json(item["result"], expanded=False)
        st.download_button("Download analysis", text, file_name=f"{data.symbol}_analysis.md",
                           mime="text/markdown", icon=":material/download:")
    else:
        st.caption("Demo mode writes the analysis from fixed rules." if engine != "claude" else
                   "Claude reads only the evidence below the answer.")


# ---------- charts ----------
left, right = st.columns(2)
with left, card("research_price"):
    head, pick = st.columns([3, 2], vertical_alignment="center")
    with head:
        card_title("Share price", f"Daily close, adjusted for splits and dividends ({price_cur})")
    span = pick.segmented_control("Range", ["6M", "1Y", "3Y", "5Y"], default="1Y", key="research_span",
                                  label_visibility="collapsed") or "1Y"
    months = {"6M": 6, "1Y": 12, "3Y": 36, "5Y": 60}[span]
    shown = data.prices[data.prices["date"] > data.prices["date"].max() - pd.DateOffset(months=months)]
    st.plotly_chart(charts.line_over_time(shown, "date", "close", "Close", date_format="%d %b %Y", fill=False),
                    width="stretch", config=charts.CONFIG)

if data.annual.empty:
    right.info("Yahoo Finance has no annual financial statements for this ticker, so only the stock is shown.",
            icon=":material/info:")
    st.stop()

ratios = annual_ratios(data.annual)
with right, card("research_income"):
    card_title("Revenue and net income", f"Fiscal years, {cur}")
    st.plotly_chart(charts.bars_by_year(ratios, "year", {"revenue": "Revenue", "net_income": "Net income"}, cur),
                    width="stretch", config=charts.CONFIG)
left, right = st.columns(2)
with left, card("research_margins"):
    card_title("Margins", "Share of revenue kept as profit")
    st.plotly_chart(charts.lines_by_year(ratios, "year", {"gross_margin_pct": "Gross", "operating_margin_pct":
                                                          "Operating", "net_margin_pct": "Net"}),
                    width="stretch", config=charts.CONFIG)

with right, card("research_balance"):
    card_title("Balance sheet", f"What the company owns and owes, {cur}")
    st.plotly_chart(charts.bars_by_year(ratios, "year", {"total_assets": "Assets", "total_liabilities": "Liabilities",
                                                         "equity": "Equity", "total_debt": "Debt"}, cur),
                    width="stretch", config=charts.CONFIG)

with card("research_table"):
    card_title("Financial statements", f"Annual, {cur}. Downloadable as CSV")
    columns = {
        "year": st.column_config.NumberColumn("Fiscal year", format="%d"),
        **{c: st.column_config.NumberColumn(c.replace("_", " ").capitalize(), format="compact")
           for c in ("revenue", "gross_profit", "operating_income", "net_income", "total_assets",
                     "total_liabilities", "equity", "total_debt", "cash", "operating_cash_flow", "free_cash_flow")},
        **{c: st.column_config.NumberColumn(c.replace("_pct", "").replace("_", " ").capitalize() + " %",
                                            format="%.1f%%")
           for c in ("revenue_growth_pct", "gross_margin_pct", "operating_margin_pct", "net_margin_pct",
                     "fcf_margin_pct", "roe_pct")},
        "debt_to_equity": st.column_config.NumberColumn("Debt / equity", format="%.2f"),
    }
    table = ratios.drop(columns=["period_end"]).sort_values("year", ascending=False)
    st.dataframe(table, hide_index=True, width="stretch", column_config=columns)
    st.download_button("Download CSV", table.to_csv(index=False).encode("utf-8"),
                       file_name=f"{data.symbol}_financials.csv", mime="text/csv", icon=":material/download:")
