"""Plotly figure builders.

These functions only DRAW already-computed results (from core.analytics). They never
calculate business numbers, so a chart can't disagree with a KPI or an agent answer.

Style rules: thin marks, light grid, one y-axis per chart, fixed color order,
hover tooltips on every mark.
"""

import pandas as pd
import plotly.graph_objects as go

# Categorical colors in fixed order (validated for color-blind separation).
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT = "#0f172a"
TEXT_MUTED = "#64748b"
GRID = "#eef0f3"
AXIS = "#e2e5ea"
FONT = "Geist, Inter, system-ui, sans-serif"
CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"]}


def _layout(fig: go.Figure, height: int = 320, y_title: str = "", x_title: str = "") -> go.Figure:
    """Shared style: quiet axes, light dashed grid, dark tooltip, compact tick labels (40k, 1.2M)."""
    fig.update_layout(
        height=height, margin=dict(l=4, r=12, t=12, b=4),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=12, color=TEXT),
        hoverlabel=dict(bgcolor=TEXT, bordercolor=TEXT, font=dict(family=FONT, color="#f8fafc", size=12)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None,
                    font=dict(color=TEXT_MUTED, size=12)),
        bargap=0.45,
    )
    fig.update_xaxes(title=dict(text=x_title, font=dict(color=TEXT_MUTED, size=12)), showgrid=False,
                     linecolor=AXIS, ticks="", tickfont=dict(color=TEXT_MUTED))
    fig.update_yaxes(title=dict(text=y_title, font=dict(color=TEXT_MUTED, size=12)), gridcolor=GRID,
                     griddash="dot", zeroline=True, zerolinecolor=AXIS, linecolor=AXIS, ticks="",
                     tickfont=dict(color=TEXT_MUTED), tickformat="~s")
    return fig


def line_over_time(data: pd.DataFrame, x: str, y: str, label: str = "Revenue",
                   date_format: str = "%b %Y") -> go.Figure:
    """A single 2px line with a soft fill; markers appear on hover with a vertical crosshair."""
    fig = go.Figure(go.Scatter(
        x=data[x], y=data[y], mode="lines", name=label,
        line=dict(color=SERIES[0], width=2),
        fill="tozeroy",
        fillgradient=dict(type="vertical", colorscale=[[0, "rgba(37,125,224,0)"], [1, "rgba(37,125,224,0.16)"]]),
        hovertemplate=f"<b>%{{y:,.0f}}</b>  {label}<br>%{{x|{date_format}}}<extra></extra>",
    ))
    fig.update_layout(hovermode="x", showlegend=False)
    fig.update_traces(hoveron="points")
    fig.update_xaxes(showspikes=True, spikecolor="#94a3b8", spikethickness=1, spikedash="dot",
                     spikemode="across", spikesnap="data")
    return _layout(fig)


def horizontal_bar(data: pd.DataFrame, category: str, value: str, label: str,
                   value_format: str = ",.0f", suffix: str = "", height: int | None = None) -> go.Figure:
    """Sorted horizontal bars (largest at the top) with the value written at the bar end."""
    data = data.sort_values(value)
    text = [f"{v:{value_format}}{suffix}" for v in data[value]]
    fig = go.Figure(go.Bar(
        x=data[value], y=data[category].astype(str), orientation="h", name=label,
        marker=dict(color=SERIES[0], cornerradius=4), text=text, textposition="outside",
        textfont=dict(color=TEXT_MUTED, size=11), cliponaxis=False,
        hovertemplate=f"<b>%{{x:{value_format}}}{suffix}</b>  {label}<br>%{{y}}<extra></extra>",
    ))
    fig.update_layout(showlegend=False, bargap=0.38)
    fig = _layout(fig, height=height or max(240, 30 * len(data) + 50))
    fig.update_xaxes(showgrid=True, gridcolor=GRID, griddash="dot", tickformat="~s", showline=False)
    # Leave room on the right so the value labels at the bar ends are not cut off.
    low, high = min(0, data[value].min()), max(0, data[value].max())
    fig.update_xaxes(range=[low * 1.25, high * 1.22 if high else 1])
    fig.update_yaxes(showgrid=False, showline=False, tickfont=dict(color=TEXT, size=12), ticksuffix="  ")
    return fig


def grouped_bars_over_time(data: pd.DataFrame, x: str, series: dict[str, str], y_title: str) -> go.Figure:
    """Side-by-side bars per month for measures sharing ONE unit (e.g. revenue and profit).

    One series needs no legend (the card title names it); two or more get one.
    """
    fig = go.Figure()
    for i, (column, label) in enumerate(series.items()):
        fig.add_bar(x=data[x], y=data[column], name=label,
                    marker=dict(color=SERIES[i], cornerradius=3),
                    hovertemplate=f"<b>%{{y:,.0f}}</b>  {label}<br>%{{x|%b %Y}}<extra></extra>")
    fig.update_layout(barmode="group", hovermode="closest", bargroupgap=0.12, showlegend=len(series) > 1)
    return _layout(fig, y_title="" if len(series) == 1 else y_title)


def chart_from_spec(spec: dict) -> go.Figure:
    """Draw a chart spec returned by the agent's generate_visualization tool.

    spec = {"type": "line"|"bar", "title", "x_label", "y_label", "data": [{"x": .., "y": ..}]}
    The numbers were already computed by core.analytics; this only draws them.
    """
    data = pd.DataFrame(spec.get("data", []), columns=["x", "y"])
    label = str(spec.get("y_label", "value")).replace("_", " ").capitalize()
    if spec.get("type") == "line":
        data["x"] = pd.to_datetime(data["x"], errors="coerce")
        return line_over_time(data.dropna(subset=["x"]), "x", "y", label=label)
    suffix = "%" if spec.get("y_label") == "margin_pct" else ""
    return horizontal_bar(data, "x", "y", label=label, suffix=suffix)
