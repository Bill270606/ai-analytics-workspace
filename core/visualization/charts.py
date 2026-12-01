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
                     tickfont=dict(color=TEXT_MUTED), exponentformat="B")
    return fig


def line_over_time(data: pd.DataFrame, x: str, y: str, label: str = "Revenue",
                   date_format: str = "%b %Y", fill: bool = True) -> go.Figure:
    """A single 2px line with a soft fill; markers appear on hover with a vertical crosshair."""
    fig = go.Figure(go.Scatter(
        x=data[x], y=data[y], mode="lines", name=label,
        line=dict(color=SERIES[0], width=2),
        fill="tozeroy" if fill else None,
        fillgradient=dict(type="vertical", colorscale=[[0, "rgba(37,125,224,0)"], [1, "rgba(37,125,224,0.16)"]])
        if fill else None,
        hovertemplate=f"<b>%{{y:,.0f}}</b>  {label}<br>%{{x|{date_format}}}<extra></extra>",
    ))
    fig.update_layout(hovermode="x", showlegend=False)
    fig.update_traces(hoveron="points")
    fig.update_xaxes(showspikes=True, spikecolor="#94a3b8", spikethickness=1, spikedash="dot",
                     spikemode="across", spikesnap="data")
    fig = _layout(fig)
    if not fill:   # prices: zoom to the actual range instead of starting at zero
        fig.update_yaxes(zeroline=False, tickformat=",.2~f")
    return fig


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
    fig.update_xaxes(showgrid=True, gridcolor=GRID, griddash="dot", exponentformat="B", showline=False)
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


# ---------- 3D (Business Analytics > 3D Explorer) ----------
# Sequential single-hue scale (light -> dark blue) for magnitude.
BLUES = [[0, "#eaf2fd"], [0.5, "#6fa8ec"], [1, "#12478c"]]


def _scene(x_title: str, y_title: str, z_title: str, axes: dict | None = None) -> dict:
    """Shared 3D scene: quiet panes and grid, axis titles, a slightly raised camera."""
    axes = axes or {}
    def axis(title, **extra):
        return dict(title=dict(text=title, font=dict(color=TEXT_MUTED, size=12)), backgroundcolor="#f8fafc",
                    gridcolor="#e2e8f0", zerolinecolor="#cbd5e1", showspikes=False,
                    tickfont=dict(color=TEXT_MUTED, size=11), **extra)
    return dict(xaxis=axis(x_title, **axes.get("x", {})), yaxis=axis(y_title, **axes.get("y", {})),
                zaxis=axis(z_title, **axes.get("z", {})), aspectmode="manual", aspectratio=dict(x=1.15, y=1, z=.75),
                camera=dict(eye=dict(x=1.45, y=1.35, z=.65), center=dict(x=0, y=0, z=-.18)))


def customers_3d(rfm: pd.DataFrame, segments: list[str]) -> go.Figure:
    """One dot per customer: days since last order x orders x revenue, colored by segment.

    Colors follow the fixed segment order (never re-assigned when a segment is missing),
    and the legend names every color, so identity never depends on color alone.
    """
    fig = go.Figure()
    for i, name in enumerate(segments):
        part = rfm[rfm["segment"] == name]
        if part.empty:
            continue
        fig.add_scatter3d(
            x=part["recency_days"], y=part["orders"], z=part["revenue"], mode="markers", name=name,
            marker=dict(size=5, color=SERIES[i % len(SERIES)], opacity=.9, line=dict(color="white", width=.5)),
            customdata=part[["customer_id"]],
            hovertemplate=("<b>%{customdata[0]}</b> · " + name + "<br>Last order %{x} days ago"
                           "<br>%{y} orders · revenue %{z:,.0f}<extra></extra>"))
    fig.update_layout(scene=_scene("Days since last order", "Orders", "Revenue", {"z": {"exponentformat": "B"}}))
    return _layout_3d(fig)


def revenue_surface(grid: pd.DataFrame, dimension_label: str) -> go.Figure:
    """Revenue as a surface over month (x) and dimension value (y). Height and color = revenue."""
    months = [m.strftime("%b %Y") for m in grid.index]
    names = [str(c) for c in grid.columns]
    z = grid.to_numpy().T   # rows = dimension values, columns = months
    fig = go.Figure(go.Surface(
        x=list(range(len(months))), y=list(range(len(names))), z=z, colorscale=BLUES,
        customdata=[[[m, n] for m in months] for n in names],
        contours=dict(z=dict(show=True, usecolormap=True, project=dict(z=True), width=1)),
        colorbar=dict(title=dict(text="Revenue", font=dict(color=TEXT_MUTED, size=12)), thickness=10, len=.6, x=.92,
                      exponentformat="B", outlinewidth=0, tickfont=dict(color=TEXT_MUTED, size=11)),
        hovertemplate="<b>%{z:,.0f}</b> revenue<br>%{customdata[1]} · %{customdata[0]}<extra></extra>",
        lighting=dict(ambient=.75, diffuse=.6, specular=.08, roughness=.9)))
    step = max(1, len(months) // 6)
    fig.update_layout(scene=_scene(
        "Month", dimension_label, "Revenue",
        {"x": {"tickvals": list(range(0, len(months), step)), "ticktext": months[::step]},
         "y": {"tickvals": list(range(len(names))), "ticktext": names},
         "z": {"exponentformat": "B"}}))
    return _layout_3d(fig)


def _layout_3d(fig: go.Figure, height: int = 560) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=0, r=0, t=10, b=0), paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=12, color=TEXT),
        hoverlabel=dict(bgcolor=TEXT, bordercolor=TEXT, font=dict(family=FONT, color="#f8fafc", size=12)),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, title=None,
                    font=dict(color=TEXT_MUTED, size=12), itemsizing="constant"),
    )
    return fig


# ---------- Company Research ----------

def bars_by_year(data: pd.DataFrame, x: str, series: dict[str, str], y_title: str = "") -> go.Figure:
    """Grouped bars per fiscal year for measures sharing ONE unit (e.g. revenue and net income)."""
    fig = go.Figure()
    labels = data[x].astype(str)
    for i, (column, label) in enumerate(series.items()):
        if column not in data:
            continue
        fig.add_bar(x=labels, y=data[column], name=label, marker=dict(color=SERIES[i], cornerradius=3),
                    hovertemplate=f"<b>%{{y:,.0f}}</b>  {label}<br>FY%{{x}}<extra></extra>")
    fig.update_layout(barmode="group", bargroupgap=0.12, showlegend=len(fig.data) > 1)
    fig = _layout(fig, y_title=y_title)
    fig.update_xaxes(type="category")
    return fig


def lines_by_year(data: pd.DataFrame, x: str, series: dict[str, str], suffix: str = "%") -> go.Figure:
    """A few ratios over fiscal years on ONE axis (all in %), with direct labels at the line ends."""
    fig = go.Figure()
    labels = data[x].astype(str)
    for i, (column, label) in enumerate(series.items()):
        if column not in data or data[column].dropna().empty:
            continue
        fig.add_scatter(x=labels, y=data[column], name=label, mode="lines+markers",
                        line=dict(color=SERIES[i], width=2), marker=dict(size=8),
                        hovertemplate=f"<b>%{{y:.1f}}{suffix}</b>  {label}<br>FY%{{x}}<extra></extra>")
    fig.update_layout(showlegend=True, hovermode="closest")
    fig = _layout(fig)
    fig.update_xaxes(type="category")
    fig.update_yaxes(tickformat=".0f", ticksuffix=suffix)
    return fig
