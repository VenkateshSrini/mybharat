"""Interactive world map tab — Plotly choropleth via gr.Plot.

All data fetched through ui/api_client.py (HTTP only).
Indicator choices loaded from HOCON at build time (no HTTP at build).
"""
import gradio as gr
import plotly.express as px
import pandas as pd

from common.hocon_config import load_indicators
from ui import api_client

# Load indicator list from config at build time — avoids HTTP call before server is up
_IND_CFG = load_indicators()["indicators"]
_IND_CHOICES = list(_IND_CFG.keys())


def _build_choropleth(indicator_id: str) -> "px.choropleth":
    if not indicator_id:
        return px.scatter_geo(title="Select an indicator to view the world map")

    data = api_client.get_worldmap(indicator_id)
    rows = data.get("rows", [])

    ind_cfg = _IND_CFG.get(indicator_id, {})
    label = ind_cfg.get("label", indicator_id)
    unit = ind_cfg.get("unit", "")

    if not rows:
        fig = px.scatter_geo(title=f"No data available for '{label}'")
        return fig

    df = pd.DataFrame(rows)
    df = df[df["value"].notna()]

    source_name = rows[0]["source_name"] if rows else ""
    source_url = rows[0]["source_url"] if rows else "#"
    retrieved_at = rows[0]["retrieved_at"][:10] if rows else ""

    fig = px.choropleth(
        df,
        locations="country_iso3",
        locationmode="ISO-3",
        color="value",
        hover_name="country_iso3",
        hover_data={
            "value": ":.2f",
            "year": True,
            "country_iso3": False,
        },
        color_continuous_scale="YlOrRd",
        title=f"{label} — World Map (latest available year)",
        labels={"value": f"{label} ({unit})"},
    )

    # Highlight India with a distinct border
    fig.add_choropleth(
        locations=["IND"],
        locationmode="ISO-3",
        z=[df.loc[df["country_iso3"] == "IND", "value"].values[0]]
        if not df[df["country_iso3"] == "IND"].empty
        else [0],
        colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
        showscale=False,
        marker_line_color="#e05c1a",
        marker_line_width=3,
        hoverinfo="skip",
    )

    fig.update_geos(
        showcoastlines=True,
        coastlinecolor="#e2e8f0",
        showland=True,
        landcolor="#f8f9fa",
        showocean=True,
        oceancolor="#dbeafe",
        showframe=False,
    )
    fig.update_layout(
        paper_bgcolor="#ffffff",
        font=dict(family="Inter, sans-serif", color="#1e293b"),
        margin=dict(l=0, r=0, t=60, b=0),
        coloraxis_colorbar=dict(title=unit),
    )

    # Embed source in hover via annotation
    fig.add_annotation(
        text=f"Source: <a href='{source_url}' target='_blank'>{source_name}</a> | Retrieved: {retrieved_at}",
        xref="paper", yref="paper", x=0, y=-0.05,
        showarrow=False, font=dict(size=10, color="#64748b"),
        xanchor="left",
    )
    return fig


def build_worldmap_tab() -> None:
    """Build the world map tab inside the current gr.Blocks context."""
    with gr.Row():
        indicator_picker = gr.Dropdown(
            label="Indicator",
            choices=_IND_CHOICES,
            value=_IND_CHOICES[0] if _IND_CHOICES else None,
            interactive=True,
            scale=2,
        )
        map_btn = gr.Button("🗺️ Show Map", variant="primary", scale=0)

    map_plot = gr.Plot(label="World Map")
    with gr.Accordion("Source & methodology", open=False):
        source_md = gr.Markdown("Select an indicator and click Show Map to see source details.")

    def load_map(indicator_id: str):
        fig = _build_choropleth(indicator_id)
        data = api_client.get_worldmap(indicator_id)
        rows = data.get("rows", [])
        if rows:
            src = rows[0]["source_name"]
            url = rows[0]["source_url"]
            ret = rows[0]["retrieved_at"][:10]
            md = f"**Source:** [{src}]({url})\n\n**Retrieved:** {ret}"
        else:
            md = "No data available."
        return fig, md

    map_btn.click(fn=load_map, inputs=[indicator_picker], outputs=[map_plot, source_md])
    indicator_picker.change(fn=load_map, inputs=[indicator_picker], outputs=[map_plot, source_md])
