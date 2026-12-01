"""Shared look and feel.

Colors, fonts and corner radius come from .streamlit/config.toml ([theme]).
This module adds what the theme cannot express: card shadows, the page header,
KPI cards, and small layout polish. Every page calls page_header() first.
"""

import html
import re

import streamlit as st

from config.settings import APP_NAME

# Design tokens, kept in one place so Python-built HTML matches the theme.
BRAND = "#1b64be"
INK = "#1d2433"
INK_MUTED = "#5b6474"
BORDER = "#e3e8f0"

CSS = """
<style>
/* ---------- layout ---------- */
.block-container {padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1360px;}
[data-testid="stHeader"] {background: transparent;}
[data-testid="stMainMenu"], [data-testid="stAppDeployButton"] {display: none;}

/* ---------- cards: bordered containers, forms, expanders ---------- */
[class*="st-key-card"], [data-testid="stForm"], [data-testid="stExpander"] details {
    background: #ffffff;
    border: 1px solid %(border)s !important;
    border-radius: 14px !important;
    box-shadow: 0 1px 2px rgba(16, 24, 40, .04), 0 1px 3px rgba(16, 24, 40, .06);
}
[data-testid="stPlotlyChart"] {border-radius: 10px;}

/* ---------- page header ---------- */
.aw-header {display: flex; align-items: flex-end; justify-content: space-between;
            gap: 1rem; margin: .2rem 0 1.3rem; flex-wrap: wrap;}
.aw-eyebrow {font-size: .75rem; font-weight: 600; letter-spacing: .08em; text-transform: uppercase;
             color: %(brand)s; margin-bottom: .25rem;}
.aw-title {font-size: 1.9rem !important; font-weight: 700; color: %(ink)s; line-height: 1.15; margin: 0; padding: 0 !important;
           letter-spacing: -.02em;}
.aw-subtitle {color: %(muted)s; font-size: .98rem; margin-top: .35rem;}
.aw-pill {display: inline-flex; align-items: center; gap: .4rem; background: #ffffff;
          border: 1px solid %(border)s; border-radius: 999px; padding: .35rem .8rem;
          font-size: .85rem; color: %(muted)s; white-space: nowrap;}
.aw-dot {width: .5rem; height: .5rem; border-radius: 50%%; background: #00a36c;}

/* ---------- KPI cards ---------- */
.aw-kpi {background: #ffffff; border: 1px solid %(border)s; border-radius: 14px; padding: 1.05rem 1.15rem;
         box-shadow: 0 1px 2px rgba(16, 24, 40, .04), 0 1px 3px rgba(16, 24, 40, .06);
         height: 148px; margin-bottom: .9rem; transition: box-shadow .15s, transform .15s;}
.aw-kpi:hover {box-shadow: 0 6px 18px rgba(16, 24, 40, .08); transform: translateY(-1px);}
.aw-kpi-top {display: flex; align-items: center; justify-content: space-between;}
.aw-kpi-label {font-size: .86rem; font-weight: 500; color: %(muted)s;}
.aw-kpi-icon {width: 2rem; height: 2rem; border-radius: 9px; display: grid; place-items: center;
              background: #eaf2fd; color: %(brand)s; font-size: 1.15rem;}
.aw-kpi-icon .material-symbols-rounded {font-family: 'Material Symbols Rounded'; font-size: 1.2rem;
                                       font-weight: 400; line-height: 1; font-style: normal;}
.aw-kpi-value {font-size: 1.85rem; font-weight: 700; color: %(ink)s; margin-top: .45rem;
               letter-spacing: -.02em; font-variant-numeric: tabular-nums;}
.aw-kpi-note {display: inline-flex; align-items: center; gap: .25rem; margin-top: .4rem; font-size: .8rem;
              font-weight: 500; padding: .12rem .5rem; border-radius: 999px; background: #f1f4f9;
              color: %(muted)s;}
.aw-up {background: #e7f6ee; color: #0b7a3e;}
.aw-down {background: #fdecec; color: #b42318;}

/* ---------- section titles inside cards ---------- */
.aw-card-title {font-weight: 600; font-size: 1rem; color: %(ink)s; margin-bottom: .1rem;}
.aw-card-sub {font-size: .82rem; color: %(muted)s; margin-bottom: .2rem;}

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {border-right: none;}
[data-testid="stSidebarNav"] a {border-radius: 8px; margin: 1px 0;}
[data-testid="stSidebarNav"] a[aria-current="page"] {background: rgba(106, 171, 241, .16);}
[data-testid="stSidebarNavSeparator"] {border-color: #22344f;}
.aw-user {display: flex; gap: .65rem; align-items: center; padding: .7rem; border-radius: 12px;
          background: #16253a; border: 1px solid #22344f; margin-bottom: .6rem;}
.aw-avatar {width: 2.2rem; height: 2.2rem; border-radius: 50%%; display: grid; place-items: center;
            background: linear-gradient(135deg, #338ced, #6a4ce2); color: #fff; font-weight: 700;}
.aw-user-name {color: #ffffff; font-weight: 600; font-size: .9rem; line-height: 1.2;}
.aw-user-mail {color: #93a3b8; font-size: .78rem; overflow: hidden; text-overflow: ellipsis;}

/* ---------- buttons, tabs, chat ---------- */
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button {
    font-weight: 600; box-shadow: 0 1px 2px rgba(16, 24, 40, .05);}
[data-baseweb="tab-list"] {gap: .25rem;}
[data-baseweb="tab"] {font-weight: 500;}
[data-testid="stChatMessage"] {background: #ffffff; border: 1px solid %(border)s; border-radius: 14px;
                               padding: 1rem 1.1rem; box-shadow: 0 1px 2px rgba(16, 24, 40, .04);}
[class*="st-key-umsg"] [data-testid="stChatMessage"] {background: #eef4fd; border-color: #d6e5fa;}
[data-testid="stChatMessageAvatarCustom"] {border-radius: 10px;}
[class*="st-key-amsg"] [data-testid="stChatMessageAvatarCustom"] {
    background: linear-gradient(135deg, #338ced, #6a4ce2);}
[class*="st-key-amsg"] [data-testid="stChatMessageAvatarCustom"] [data-testid="stIconMaterial"] {
    color: #ffffff !important;}
[class*="st-key-umsg"] [data-testid="stChatMessageAvatarCustom"] {background: #dbe7f8;}
[class*="st-key-umsg"] [data-testid="stChatMessageAvatarCustom"] [data-testid="stIconMaterial"] {
    color: %(brand)s !important;}
[data-testid="stChatInput"] {border-radius: 14px; box-shadow: 0 4px 16px rgba(16, 24, 40, .08);}
[data-testid="stChatInputSubmitButton"] {background: %(brand)s !important; color: #ffffff !important;
                                         border-radius: 10px !important;}
[data-testid="stChatInputSubmitButton"]:disabled {background: #c9d3e3 !important;}

/* ---------- AI assistant chat ---------- */
.aw-status {display: inline-flex; align-items: center; gap: .45rem; color: %(muted)s; font-size: .9rem;}
.aw-badge {display: inline-flex; align-items: center; gap: .3rem; border-radius: 999px; padding: .15rem .6rem;
           font-size: .78rem; font-weight: 600; background: #eaf2fd; color: %(brand)s;}
.aw-badge-demo {background: #fff4e0; color: #8a5300;}
.aw-urow {display: flex; justify-content: flex-end; align-items: flex-start; gap: .6rem; margin: .4rem 0 1rem;}
.aw-ucol {max-width: 72%%; display: flex; flex-direction: column; align-items: flex-end;}
.aw-ububble {background: #eaf0fd; border: 1px solid #d6e2fa; color: %(ink)s; padding: .7rem 1rem;
             border-radius: 16px 16px 4px 16px; line-height: 1.5; overflow-wrap: anywhere;}
.aw-time {font-size: .75rem; color: %(muted)s; margin-top: .3rem;}
.aw-uavatar {width: 2.1rem; height: 2.1rem; border-radius: 50%%; flex: none; display: grid; place-items: center;
             background: #dbe7f8; color: %(brand)s;}
.aw-uavatar .material-symbols-rounded {font-family: 'Material Symbols Rounded'; font-size: 1.2rem; font-style: normal;}
.aw-hero {text-align: center; margin: 2.2rem auto 1.2rem; max-width: 560px;}
.aw-hero-icon {width: 3.4rem; height: 3.4rem; margin: 0 auto .8rem; border-radius: 50%%; display: grid;
               place-items: center; color: #ffffff; background: linear-gradient(135deg, #338ced, #6a4ce2);}
.aw-hero-icon .material-symbols-rounded {font-family: 'Material Symbols Rounded'; font-size: 1.8rem; font-style: normal;}
.aw-hero h3 {margin: 0 0 .3rem; padding: 0 !important; color: %(ink)s;}
.aw-hero p {color: %(muted)s; margin: 0;}
[class*="st-key-chartcard"] {background: #ffffff; border: 1px solid %(border)s !important; border-radius: 14px !important;
                             box-shadow: 0 1px 2px rgba(16, 24, 40, .04);}
.aw-chart-title {font-weight: 600; color: %(ink)s; font-size: .95rem;}
.aw-chart-value {font-size: 1.6rem; font-weight: 700; color: %(ink)s; letter-spacing: -.02em;
                 font-variant-numeric: tabular-nums; line-height: 1.2; margin-top: .15rem;}
.aw-chart-note {font-size: .82rem; color: %(muted)s;}
[class*="st-key-chips"] .stButton > button {border-radius: 999px; font-weight: 500; font-size: .85rem;
                                            background: #ffffff; border: 1px solid #cfdcf0; color: %(brand)s;
                                            box-shadow: none; padding: .25rem .85rem; min-height: 2rem;}
[class*="st-key-chips"] .stButton > button:hover {background: #eaf2fd; border-color: %(brand)s;}
</style>
""" % {"brand": BRAND, "ink": INK, "muted": INK_MUTED, "border": BORDER}


def apply_theme() -> None:
    """Configure the page and inject global CSS. Call once, at the top of app.py."""
    st.set_page_config(page_title=APP_NAME, page_icon=":material/insights:", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str, eyebrow: str = "") -> None:
    """Title block at the top of each page, with the company/dataset pill on the right."""
    user = st.session_state.get("user") or {}
    pill = ""
    if user:
        pill = (f'<span class="aw-pill"><span class="aw-dot"></span>'
                f'{html.escape(user.get("company_name", ""))}</span>')
    st.markdown(
        f'<div class="aw-header"><div>'
        f'{f"<div class=aw-eyebrow>{html.escape(eyebrow)}</div>" if eyebrow else ""}'
        f'<h1 class="aw-title">{html.escape(title)}</h1>'
        f'<div class="aw-subtitle">{html.escape(subtitle)}</div></div>{pill}</div>',
        unsafe_allow_html=True,
    )


def card(name: str):
    """A white card (bordered container). Use:  with card("revenue"): ...

    name must be unique on the page. The key gives the container the CSS class
    st-key-card_<name>, which the stylesheet above turns into a white card.
    """
    safe = re.sub(r"[^a-zA-Z0-9_-]", "_", name)
    return st.container(border=True, key=f"card_{safe}")


def card_title(title: str, subtitle: str = "") -> None:
    """Bold title (and optional grey line) at the top of a card."""
    sub = f'<div class="aw-card-sub">{html.escape(subtitle)}</div>' if subtitle else ""
    st.markdown(f'<div class="aw-card-title">{html.escape(title)}</div>{sub}', unsafe_allow_html=True)


def kpi_card(column, label: str, value: str, icon: str, note: str = "", trend: str = "",
             help_text: str = "") -> None:
    """One KPI tile. icon = a Material Symbols name, e.g. 'payments'.

    trend: "up" or "down" colors the note green/red (with an arrow, so color is not the only cue).
    """
    arrow = {"up": "↑ ", "down": "↓ "}.get(trend, "")
    note_html = (f'<div class="aw-kpi-note {"aw-" + trend if trend else ""}">{arrow}{html.escape(note)}</div>'
                 if note else "")
    title_attr = f' title="{html.escape(help_text)}"' if help_text else ""
    column.markdown(
        f'<div class="aw-kpi"{title_attr}><div class="aw-kpi-top">'
        f'<span class="aw-kpi-label">{html.escape(label)}</span>'
        f'<span class="aw-kpi-icon"><span class="material-symbols-rounded">{icon}</span></span></div>'
        f'<div class="aw-kpi-value">{html.escape(value)}</div>{note_html}</div>',
        unsafe_allow_html=True,
    )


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
    """A chat message styled by role. Use:  with chat_bubble("user", "3"): ...

    The keyed wrapper (st-key-umsg_* / st-key-amsg_*) lets the stylesheet color
    user and assistant messages differently.
    """
    prefix = "umsg" if role == "user" else "amsg"
    return st.container(key=f"{prefix}_{key}").chat_message(role, avatar=AVATARS.get(role))


def user_bubble(text: str, time: str = "") -> None:
    """The user's message: right-aligned bubble with the time and an avatar on the right.

    The text is HTML-escaped, so anything the user types is shown as plain text.
    """
    time_html = f'<div class="aw-time">{html.escape(time)}</div>' if time else ""
    st.markdown(
        f'<div class="aw-urow"><div class="aw-ucol"><div class="aw-ububble">{html.escape(text).replace(chr(10), "<br>")}</div>'
        f'{time_html}</div><div class="aw-uavatar"><span class="material-symbols-rounded">person</span></div></div>',
        unsafe_allow_html=True,
    )
