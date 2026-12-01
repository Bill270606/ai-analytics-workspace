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
TEXT = "#191919"
TEXT_MUTED = "#666666"
GRID = "#ececec"
FONT = "Inter, Source Sans Pro, system-ui, sans-serif"


def _layout(fig: go.Figure, height: int = 340, y_title: str = "", x_title: str = "") -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=8, r=16, t=16, b=8),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=13, color=TEXT),
        hoverlabel=dict(bgcolor="white", font=dict(family=FONT, color=TEXT), bordercolor=GRID),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
        bargap=0.35,
    )
    fig.update_xaxes(title=x_title, showgrid=False, linecolor=GRID, tickfont=dict(color=TEXT_MUTED))
    fig.update_yaxes(title=y_title, gridcolor=GRID, zeroline=True, zerolinecolor="#cfcfcf",
                     tickfont=dict(color=TEXT_MUTED))
    return fig


def line_over_time(data: pd.DataFrame, x: str, y: str, label: str = "Revenue") -> go.Figure:
    """A single 2px line with markers and a crosshair-style unified hover."""
    fig = go.Figure(go.Scatter(
        x=data[x], y=data[y], mode="lines+markers", name=label,
        line=dict(color=SERIES[0], width=2), marker=dict(size=6),
        fill="tozeroy", fillcolor="rgba(37,125,224,0.08)",
        hovertemplate=f"%{{x|%b %Y}}<br>{label}: %{{y:,.0f}}<extra></extra>",
    ))
    fig.update_layout(hovermode="x unified", showlegend=False)
    fig.update_xaxes(showspikes=True, spikecolor="#bbbbbb", spikethickness=1, spikedash="solid")
    return _layout(fig, y_title=label)


def horizontal_bar(data: pd.DataFrame, category: str, value: str, label: str,
                   value_format: str = ",.0f", suffix: str = "", height: int | None = None) -> go.Figure:
    """Sorted horizontal bars (largest at the top) with the value written at the bar end."""
    data = data.sort_values(value)
    text = [f"{v:{value_format}}{suffix}" for v in data[value]]
    fig = go.Figure(go.Bar(
        x=data[value], y=data[category].astype(str), orientation="h", name=label,
        marker=dict(color=SERIES[0], cornerradius=4), text=text, textposition="outside",
        textfont=dict(color=TEXT_MUTED, size=12), cliponaxis=False,
        hovertemplate=f"%{{y}}<br>{label}: %{{x:{value_format}}}{suffix}<extra></extra>",
    ))
    fig.update_layout(showlegend=False)
    fig = _layout(fig, height=height or max(260, 34 * len(data) + 60), x_title=label)
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    # Leave room on the right so the value labels at the bar ends are not cut off.
    low, high = min(0, data[value].min()), max(0, data[value].max())
    fig.update_xaxes(range=[low * 1.25, high * 1.25 if high else 1])
    fig.update_yaxes(showgrid=False)
    return fig


def grouped_bars_over_time(data: pd.DataFrame, x: str, series: dict[str, str], y_title: str) -> go.Figure:
    """Side-by-side bars per month for measures sharing ONE unit (e.g. revenue and profit)."""
    fig = go.Figure()
    for i, (column, label) in enumerate(series.items()):
        fig.add_bar(x=data[x], y=data[column], name=label,
                    marker=dict(color=SERIES[i], cornerradius=4, line=dict(color="white", width=1)),
                    hovertemplate=f"%{{x|%b %Y}}<br>{label}: %{{y:,.0f}}<extra></extra>")
    fig.update_layout(barmode="group", hovermode="x unified", bargroupgap=0.08)
    return _layout(fig, y_title=y_title)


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
