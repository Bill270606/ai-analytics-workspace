"""Shared look and feel.

Colors, fonts and corner radius come from .streamlit/config.toml ([theme]).
This module adds what the theme cannot express: flat cards with hairline borders,
the page header, the KPI strip with sparklines, highlights, chat bubbles and small
layout polish. Every page calls page_header() first.

Design rules (why it does not look "plastic"):
- Flat surfaces: 1px hairline borders, almost no shadow, no hover jumps.
- One accent color (brand blue) used sparingly; everything else is ink and gray.
- Hierarchy from type size and weight, not from colored boxes.
- Numbers use tabular figures so columns of digits line up.
"""

import html
import re

import streamlit as st

from config.settings import APP_NAME

# Design tokens, kept in one place so Python-built HTML matches the theme.
BRAND = "#1b64be"
INK = "#0f172a"
INK_2 = "#334155"
INK_MUTED = "#64748b"
BORDER = "#e6e8ec"
SURFACE = "#ffffff"
CANVAS = "#f8f9fb"
UP = "#047857"     # green text on #ecfdf5 passes 4.5:1
DOWN = "#b42318"   # red text on #fef3f2 passes 4.5:1

CSS = """
<style>
/* ---------- base ---------- */
html, body, [class*="st-"] {-webkit-font-smoothing: antialiased; font-feature-settings: "cv11", "ss01";}
.block-container {padding-top: 1.4rem; padding-bottom: 4rem; max-width: 1320px;}
[data-testid="stHeader"] {background: transparent;}
[data-testid="stMainMenu"], [data-testid="stAppDeployButton"] {display: none;}
h1, h2, h3, h4 {letter-spacing: -.02em;}
.material-symbols-rounded {font-family: 'Material Symbols Rounded'; font-weight: 400; font-style: normal;
                           line-height: 1; display: inline-block;}

/* ---------- cards: bordered containers, forms, expanders ---------- */
[class*="st-key-card"], [data-testid="stForm"], [data-testid="stExpander"] details {
    background: %(surface)s;
    border: 1px solid %(border)s !important;
    border-radius: 12px !important;
    box-shadow: 0 1px 2px rgba(15, 23, 42, .03);
}
[class*="st-key-card"], [data-testid="stForm"] {padding: 1.1rem 1.2rem 1rem !important;}
[data-testid="stExpander"] summary:hover {background: #f8fafc;}

/* ---------- inputs: white fields with a hairline border ---------- */
[data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="base-input"],
[data-testid="stDateInputField"], [data-baseweb="textarea"] {
    background: %(surface)s !important; border-color: %(border)s !important;}
[data-baseweb="input"] input, [data-baseweb="base-input"] input, [data-baseweb="input"] > div {
    background: transparent !important;}
[data-testid="stTextInputRootElement"] {background: %(surface)s !important;}
[data-baseweb="select"] > div:hover, [data-baseweb="input"]:hover {border-color: #cbd5e1 !important;}
[data-testid="stWidgetLabel"] p {font-size: .8rem; font-weight: 500; color: %(ink2)s;}
[data-baseweb="tag"] {background: #eef4fc !important; color: %(brand)s !important; border-radius: 6px !important;}

/* ---------- buttons ---------- */
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button {
    font-weight: 500; border-radius: 8px; box-shadow: 0 1px 1px rgba(15, 23, 42, .04);
    transition: background .12s, border-color .12s, color .12s;}
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"] {
    background: %(surface)s; border-color: %(border)s; color: %(ink)s;}
[data-testid="stBaseButton-secondary"]:hover {border-color: #cbd5e1; background: #f8fafc; color: %(ink)s;}
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
    background: %(ink)s; border-color: %(ink)s; color: #ffffff;}
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {
    background: #1e293b; border-color: #1e293b; color: #ffffff;}
[data-testid="stBaseButton-tertiary"] {color: %(ink_muted)s; font-weight: 500;}
[data-testid="stBaseButton-tertiary"]:hover {color: %(brand)s;}

/* ---------- segmented control (period presets) ---------- */
[data-testid="stButtonGroup"] button {font-weight: 500; font-size: .85rem;}

/* ---------- tabs ---------- */
[data-baseweb="tab-list"] {gap: 1.4rem; border-bottom: 1px solid %(border)s;}
[data-baseweb="tab"] {font-weight: 500; padding-left: 0; padding-right: 0; color: %(ink_muted)s;}
[data-baseweb="tab"][aria-selected="true"] {color: %(ink)s;}
[data-baseweb="tab-highlight"] {background: %(ink)s !important; height: 2px;}
[data-baseweb="tab-border"] {display: none;}

/* ---------- alerts: quieter ---------- */
[data-testid="stAlertContainer"] {border-radius: 10px; border: 1px solid rgba(15, 23, 42, .06);}

/* ---------- dataframes ---------- */
[data-testid="stDataFrame"] {border: 1px solid %(border)s; border-radius: 10px; overflow: hidden;}

/* ---------- page header ---------- */
.aw-header {display: flex; align-items: flex-end; justify-content: space-between;
            gap: 1rem; margin: .1rem 0 1.4rem; flex-wrap: wrap;}
.aw-crumb {font-size: .8rem; font-weight: 500; color: %(ink_muted)s; margin-bottom: .35rem;}
.aw-crumb b {color: %(ink2)s; font-weight: 500;}
.aw-title {font-size: 1.7rem !important; font-weight: 650; color: %(ink)s; line-height: 1.15; margin: 0;
           padding: 0 !important; letter-spacing: -.03em;}
.aw-subtitle {color: %(ink_muted)s; font-size: .95rem; margin-top: .3rem;}
.aw-pill {display: inline-flex; align-items: center; gap: .45rem; background: %(surface)s;
          border: 1px solid %(border)s; border-radius: 8px; padding: .35rem .7rem;
          font-size: .82rem; font-weight: 500; color: %(ink2)s; white-space: nowrap;}
.aw-dot {width: .45rem; height: .45rem; border-radius: 50%%; background: #10b981;
         box-shadow: 0 0 0 3px rgba(16, 185, 129, .15);}

/* ---------- KPI strip: one card, cells split by hairlines ---------- */
.aw-strip {display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 1px;
           background: %(border)s; border: 1px solid %(border)s; border-radius: 12px; overflow: hidden;
           box-shadow: 0 1px 2px rgba(15, 23, 42, .03); margin-bottom: 1rem;}
@media (max-width: 1250px) {.aw-strip {grid-template-columns: repeat(3, minmax(0, 1fr));}}
@media (max-width: 640px) {.aw-strip {grid-template-columns: repeat(2, minmax(0, 1fr));}}
.aw-cell {background: %(surface)s; padding: 1rem 1.1rem .75rem; min-width: 0; position: relative;}
.aw-cell-label {font-size: .8rem; font-weight: 500; color: %(ink_muted)s; display: flex; align-items: center;
                gap: .35rem; white-space: nowrap;}
.aw-cell-label .material-symbols-rounded {font-size: .95rem; color: #94a3b8;}
.aw-cell-value {font-size: 1.6rem; font-weight: 600; color: %(ink)s; margin-top: .35rem;
                letter-spacing: -.03em; font-variant-numeric: tabular-nums; line-height: 1.1;}
.aw-cell-foot {display: flex; align-items: center; gap: .4rem; margin-top: .45rem; font-size: .76rem;
               color: %(ink_muted)s; min-height: 1.3rem; white-space: nowrap; overflow: hidden;}
.aw-cell-foot span:last-child {overflow: hidden; text-overflow: ellipsis;}
.aw-delta {display: inline-flex; align-items: center; font-weight: 600; font-size: .74rem; padding: .08rem .4rem;
           border-radius: 6px; font-variant-numeric: tabular-nums; background: #f1f5f9; color: %(ink2)s;}
.aw-delta.aw-up {background: #ecfdf5; color: %(up)s;}
.aw-delta.aw-down {background: #fef3f2; color: %(down)s;}
.aw-spark {display: block; width: 100%%; height: 34px; margin-top: .55rem;}

/* ---------- small KPI tile (data pages) ---------- */
.aw-kpi {background: %(surface)s; border: 1px solid %(border)s; border-radius: 12px; padding: .95rem 1.1rem;
         box-shadow: 0 1px 2px rgba(15, 23, 42, .03); margin-bottom: .9rem; min-height: 124px;}
.aw-kpi-label {font-size: .8rem; font-weight: 500; color: %(ink_muted)s; display: flex; gap: .35rem;
               align-items: center;}
.aw-kpi-label .material-symbols-rounded {font-size: .95rem; color: #94a3b8;}
.aw-kpi-value {font-size: 1.55rem; font-weight: 600; color: %(ink)s; margin-top: .35rem;
               letter-spacing: -.03em; font-variant-numeric: tabular-nums;}
.aw-kpi-note {display: inline-flex; align-items: center; margin-top: .4rem; font-size: .75rem; font-weight: 500;
              padding: .08rem .45rem; border-radius: 6px; background: #f1f5f9; color: %(ink2)s;}
.aw-kpi-note.aw-up {background: #ecfdf5; color: %(up)s;}
.aw-kpi-note.aw-down {background: #fef3f2; color: %(down)s;}

/* ---------- card titles and highlights ---------- */
.aw-card-title {font-weight: 600; font-size: .95rem; color: %(ink)s; letter-spacing: -.01em;}
.aw-card-sub {font-size: .8rem; color: %(ink_muted)s; margin-top: .1rem;}
.aw-hl {display: flex; gap: .75rem; padding: .7rem 0; border-top: 1px solid #f1f3f6;}
.aw-hl:first-child {border-top: none; padding-top: .3rem;}
.aw-hl-icon {width: 1.9rem; height: 1.9rem; flex: none; border-radius: 8px; display: grid; place-items: center;
             border: 1px solid %(border)s; color: %(ink2)s;}
.aw-hl-icon .material-symbols-rounded {font-size: 1.05rem;}
.aw-hl-title {font-size: .78rem; font-weight: 500; color: %(ink_muted)s;}
.aw-hl-text {font-size: .9rem; color: %(ink)s; line-height: 1.45;}

/* ---------- sidebar: light, quiet ---------- */
[data-testid="stSidebar"] {border-right: 1px solid %(border)s;}
[data-testid="stSidebarNav"] a {border-radius: 7px; margin: 1px 0; padding-top: .3rem; padding-bottom: .3rem;}
[data-testid="stSidebarNav"] a span {font-weight: 500;}
[data-testid="stSidebarNav"] a:hover {background: #f1f5f9;}
[data-testid="stSidebarNav"] a[aria-current="page"] {background: #eef2f7;}
[data-testid="stSidebarNav"] a[aria-current="page"] span {color: %(ink)s; font-weight: 600;}
[data-testid="stNavSectionHeader"] {font-size: .7rem !important; text-transform: uppercase; letter-spacing: .07em;
                                    color: #94a3b8 !important; font-weight: 600;}
[data-testid="stSidebarNavSeparator"] {border-color: %(border)s;}
.aw-user {display: flex; gap: .65rem; align-items: center; padding: .6rem .65rem; border-radius: 10px;
          border: 1px solid %(border)s; background: %(surface)s; margin-bottom: .6rem;}
.aw-avatar {width: 2rem; height: 2rem; border-radius: 8px; display: grid; place-items: center; flex: none;
            background: %(ink)s; color: #fff; font-weight: 600; font-size: .85rem;}
.aw-user-name {color: %(ink)s; font-weight: 600; font-size: .85rem; line-height: 1.25;}
.aw-user-mail {color: %(ink_muted)s; font-size: .75rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;}

/* ---------- chat ---------- */
[data-testid="stChatMessage"] {background: %(surface)s; border: 1px solid %(border)s; border-radius: 12px;
                               padding: 1rem 1.1rem; box-shadow: 0 1px 2px rgba(15, 23, 42, .03);}
[data-testid="stChatMessageAvatarCustom"] {border-radius: 8px;}
[class*="st-key-amsg"] [data-testid="stChatMessageAvatarCustom"] {background: %(ink)s;}
[class*="st-key-amsg"] [data-testid="stChatMessageAvatarCustom"] [data-testid="stIconMaterial"] {
    color: #ffffff !important;}
[data-testid="stChatInput"] {border-radius: 12px; border-color: %(border)s;
                             box-shadow: 0 8px 24px rgba(15, 23, 42, .06);}
[data-testid="stChatInputSubmitButton"] {background: %(ink)s !important; color: #ffffff !important;
                                         border-radius: 8px !important;}
[data-testid="stChatInputSubmitButton"]:disabled {background: #cbd5e1 !important;}
.aw-status {display: inline-flex; align-items: center; gap: .5rem; color: %(ink_muted)s; font-size: .88rem;}
.aw-badge {display: inline-flex; align-items: center; border-radius: 6px; padding: .12rem .5rem;
           font-size: .74rem; font-weight: 600; background: #eef4fc; color: %(brand)s;}
.aw-badge-demo {background: #fff7e6; color: #8a5300;}
.aw-urow {display: flex; justify-content: flex-end; align-items: flex-start; gap: .6rem; margin: .4rem 0 1rem;}
.aw-ucol {max-width: 72%%; display: flex; flex-direction: column; align-items: flex-end;}
.aw-ububble {background: %(ink)s; color: #f8fafc; padding: .65rem .95rem;
             border-radius: 14px 14px 4px 14px; line-height: 1.5; overflow-wrap: anywhere;}
.aw-time {font-size: .72rem; color: #94a3b8; margin-top: .3rem;}
.aw-uavatar {width: 2rem; height: 2rem; border-radius: 8px; flex: none; display: grid; place-items: center;
             background: %(surface)s; border: 1px solid %(border)s; color: %(ink2)s;}
.aw-uavatar .material-symbols-rounded {font-size: 1.1rem;}
.aw-empty {text-align: center; margin: 2.4rem auto 1.3rem; max-width: 560px;}
.aw-empty-icon {width: 3rem; height: 3rem; margin: 0 auto .9rem; border-radius: 12px; display: grid;
                place-items: center; color: #ffffff; background: %(ink)s;}
.aw-empty-icon .material-symbols-rounded {font-size: 1.6rem;}
.aw-empty h3 {margin: 0 0 .35rem; padding: 0 !important; color: %(ink)s; font-weight: 600;}
.aw-empty p {color: %(ink_muted)s; margin: 0;}
[class*="st-key-chartcard"] {background: %(surface)s; border: 1px solid %(border)s !important;
                             border-radius: 12px !important;}
.aw-chart-title {font-weight: 600; color: %(ink)s; font-size: .92rem;}
.aw-chart-value {font-size: 1.5rem; font-weight: 600; color: %(ink)s; letter-spacing: -.03em;
                 font-variant-numeric: tabular-nums; line-height: 1.2; margin-top: .15rem;}
.aw-chart-note {font-size: .8rem; color: %(ink_muted)s;}
[class*="st-key-chips"] .stButton > button {border-radius: 8px; font-weight: 500; font-size: .84rem;
                                            background: %(surface)s; border: 1px solid %(border)s; color: %(ink2)s;
                                            box-shadow: none; padding: .25rem .8rem; min-height: 2rem;}
[class*="st-key-chips"] .stButton > button:hover {border-color: #cbd5e1; color: %(ink)s; background: #f8fafc;}

/* ---------- focus ring for keyboard users ---------- */
button:focus-visible, a:focus-visible {outline: 2px solid %(brand)s !important; outline-offset: 2px;}
</style>
""" % {"brand": BRAND, "ink": INK, "ink2": INK_2, "ink_muted": INK_MUTED, "border": BORDER,
       "surface": SURFACE, "up": UP, "down": DOWN}


def apply_theme() -> None:
    """Configure the page and inject global CSS. Call once, at the top of app.py."""
    st.set_page_config(page_title=APP_NAME, page_icon=":material/insights:", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str, eyebrow: str = "") -> None:
    """Title block at the top of each page: 'Section / Page' crumb, title, subtitle, company pill."""
    user = st.session_state.get("user") or {}
    pill = ""
    if user:
        pill = (f'<span class="aw-pill"><span class="aw-dot"></span>'
                f'{html.escape(user.get("company_name", ""))}</span>')
    crumb = (f'<div class="aw-crumb">{html.escape(eyebrow)} / <b>{html.escape(title)}</b></div>'
             if eyebrow else "")
    st.markdown(
        f'<div class="aw-header"><div>{crumb}'
        f'<h1 class="aw-title">{html.escape(title)}</h1>'
        f'<div class="aw-subtitle">{html.escape(subtitle)}</div></div>{pill}</div>',
        unsafe_allow_html=True,
    )


def card(name: str):
    """A white card (bordered container). Use:  with card("revenue"): ...

    name must be unique on the page. The key gives the container the CSS class
    st-key-card_<name>, which the stylesheet above turns into a card.
    """
    safe = re.sub(r"[^a-zA-Z0-9_-]", "_", name)
    return st.container(border=True, key=f"card_{safe}")


def card_title(title: str, subtitle: str = "") -> None:
    """Bold title (and optional grey line) at the top of a card."""
    sub = f'<div class="aw-card-sub">{html.escape(subtitle)}</div>' if subtitle else ""
    st.markdown(f'<div class="aw-card-title">{html.escape(title)}</div>{sub}', unsafe_allow_html=True)


def _trend_class(trend: str) -> str:
    return {"up": " aw-up", "down": " aw-down"}.get(trend, "")


def kpi_card(column, label: str, value: str, icon: str, note: str = "", trend: str = "",
             help_text: str = "") -> None:
    """One small KPI tile. icon = a Material Symbols name, e.g. 'payments'.

    trend: "up" or "down" colors the note green/red (with an arrow, so color is not the only cue).
    """
    arrow = {"up": "↑ ", "down": "↓ "}.get(trend, "")
    note_html = (f'<div class="aw-kpi-note{_trend_class(trend)}">{arrow}{html.escape(note)}</div>'
                 if note else "")
    title_attr = f' title="{html.escape(help_text)}"' if help_text else ""
    column.markdown(
        f'<div class="aw-kpi"{title_attr}><div class="aw-kpi-label">'
        f'<span class="material-symbols-rounded">{icon}</span>{html.escape(label)}</div>'
        f'<div class="aw-kpi-value">{html.escape(value)}</div>{note_html}</div>',
        unsafe_allow_html=True,
    )


def sparkline_svg(values: list[float], color: str = BRAND) -> str:
    """A tiny trend line as inline SVG (no axes). Empty string when there are < 2 points."""
    points = [float(v) for v in values if v is not None and v == v]  # drop None and NaN
    if len(points) < 2:
        return ""
    low, high = min(points), max(points)
    span = (high - low) or 1.0
    step = 100 / (len(points) - 1)
    xy = [(i * step, 32 - 28 * (v - low) / span) for i, v in enumerate(points)]
    line = " ".join(f"{x:.2f},{y:.2f}" for x, y in xy)
    area = f"M0,34 L{line.replace(' ', ' L')} L100,34 Z"
    return (f'<svg class="aw-spark" viewBox="0 0 100 34" preserveAspectRatio="none" aria-hidden="true">'
            f'<path d="{area}" fill="{color}" fill-opacity=".07"/>'
            f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="1.6" '
            f'stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>')


def kpi_strip(items: list[dict]) -> None:
    """All headline KPIs in one card, split by hairlines.

    Each item: {"label", "value", "icon", "delta" (e.g. "+12.4%"), "trend" ("up"/"down"/""),
    "foot" (grey text after the delta), "help" (tooltip), "spark" (list of numbers)}.
    """
    cells = []
    for item in items:
        trend = item.get("trend", "")
        arrow = {"up": "↑ ", "down": "↓ "}.get(trend, "")
        delta = (f'<span class="aw-delta{_trend_class(trend)}">{arrow}{html.escape(item["delta"])}</span>'
                 if item.get("delta") else "")
        foot = html.escape(item.get("foot", ""))
        title = f' title="{html.escape(item["help"])}"' if item.get("help") else ""
        cells.append(
            f'<div class="aw-cell"{title}><div class="aw-cell-label">'
            f'<span class="material-symbols-rounded">{item.get("icon", "")}</span>{html.escape(item["label"])}</div>'
            f'<div class="aw-cell-value">{html.escape(item["value"])}</div>'
            f'<div class="aw-cell-foot">{delta}<span>{foot}</span></div>'
            f'{sparkline_svg(item.get("spark") or [])}</div>')
    st.markdown(f'<div class="aw-strip">{"".join(cells)}</div>', unsafe_allow_html=True)


def highlight_list(items: list[dict]) -> None:
    """Rows of {"icon", "title", "text"} facts, as computed by core.analytics.highlights."""
    rows = "".join(
        f'<div class="aw-hl"><div class="aw-hl-icon"><span class="material-symbols-rounded">'
        f'{html.escape(h["icon"])}</span></div><div><div class="aw-hl-title">{html.escape(h["title"])}</div>'
        f'<div class="aw-hl-text">{html.escape(h["text"])}</div></div></div>' for h in items)
    st.markdown(rows, unsafe_allow_html=True)


def sidebar_user(name: str, email: str, company: str) -> None:
    """Avatar + company + email block at the bottom of the sidebar."""
    initial = html.escape((company or name or "?")[:1].upper())
    st.sidebar.markdown(
        f'<div class="aw-user"><div class="aw-avatar">{initial}</div><div style="min-width:0">'
        f'<div class="aw-user-name">{html.escape(company)}</div>'
        f'<div class="aw-user-mail">{html.escape(email)}</div></div></div>',
        unsafe_allow_html=True,
    )


AVATARS = {"user": ":material/person:", "assistant": ":material/smart_toy:"}


def chat_bubble(role: str, key: str):
    """A chat message styled by role. Use:  with chat_bubble("assistant", "3"): ...

    The keyed wrapper (st-key-umsg_* / st-key-amsg_*) lets the stylesheet style
    user and assistant messages differently.
    """
    prefix = "umsg" if role == "user" else "amsg"
    return st.container(key=f"{prefix}_{key}").chat_message(role, avatar=AVATARS.get(role))


def user_bubble(text: str, time: str = "") -> None:
    """The user's message: right-aligned bubble with the time and an avatar on the right.

    The text is HTML-escaped, so anything the user types is shown as plain text.
    """
    time_html = f'<div class="aw-time">{html.escape(time)}</div>' if time else ""
    body = html.escape(text).replace("\n", "<br>")
    st.markdown(
        f'<div class="aw-urow"><div class="aw-ucol"><div class="aw-ububble">{body}</div>'
        f'{time_html}</div><div class="aw-uavatar"><span class="material-symbols-rounded">person</span></div></div>',
        unsafe_allow_html=True,
    )
