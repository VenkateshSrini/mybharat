"""Country comparison tab — grouped bar chart (Plotly) via gr.Plot.

All data fetched through ui/api_client.py (HTTP only).
Indicator choices are loaded from HOCON at build time (no HTTP needed).
"""
import gradio as gr
import plotly.graph_objects as go

from common.countries import all_country_names, name_to_iso3, iso3_to_name
from common.hocon_config import load_indicators
from ui import api_client

_DEFAULT_COUNTRIES = ["India", "China", "United States", "Brazil", "United Kingdom"]

# Load indicator list from config at build time — avoids HTTP call before server is up
_IND_CFG = load_indicators()["indicators"]
_IND_CHOICES = list(_IND_CFG.keys())
_IND_LABELS = {k: v["label"] for k, v in _IND_CFG.items()}


def _build_comparison_chart(indicator_id: str, country_names: list[str]) -> go.Figure:
    iso3_list = [name_to_iso3(n) for n in country_names if name_to_iso3(n)]
    if not iso3_list or not indicator_id:
        fig = go.Figure()
        fig.update_layout(title="Select countries and an indicator to compare")
        return fig

    data = api_client.get_compare(indicator_id, iso3_list)
    rows = data.get("rows", [])

    # Use HOCON label; fall back to live API for richer metadata if available
    ind_cfg = _IND_CFG.get(indicator_id, {})
    label = ind_cfg.get("label", indicator_id)
    unit = ind_cfg.get("unit", "")

    if not rows:
        fig = go.Figure()
        fig.update_layout(title=f"No data available for '{label}'")
        return fig

    country_labels = [iso3_to_name(r["country_iso3"]) for r in rows]
    values = [r["value"] for r in rows]
    years = [r["year"] for r in rows]
    source_names = [r["source_name"] for r in rows]

    fig = go.Figure(
        go.Bar(
            x=country_labels,
            y=values,
            marker_color=["#e05c1a" if iso3_to_name(r["country_iso3"]) in country_names else "#94a3b8" for r in rows],
            customdata=list(zip(years, source_names)),
            hovertemplate=(
                "<b>%{x}</b><br>"
                f"{label}: %{{y:.2f}} {unit}<br>"
                "Year: %{customdata[0]}<br>"
                "Source: %{customdata[1]}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        title=dict(text=f"{label} — Country Comparison", font=dict(size=16)),
        xaxis_title="Country",
        yaxis_title=f"{label} ({unit})",
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        font=dict(family="Inter, sans-serif", color="#1e293b"),
        margin=dict(l=60, r=20, t=60, b=60),
    )
    return fig


def _build_radar_chart(indicator_ids: list[str], country_names: list[str]) -> go.Figure:
    iso3_list = [name_to_iso3(n) for n in country_names if name_to_iso3(n)]
    indicators_list = api_client.get_indicators()
    meta_map = {i["id"]: i for i in indicators_list}

    fig = go.Figure()
    for iso3 in iso3_list:
        country_data = api_client.get_country_latest(iso3)
        obs_map = {o["indicator_id"]: o for o in country_data.get("observations", [])}
        r_vals, theta = [], []
        for ind_id in indicator_ids:
            if ind_id in obs_map and obs_map[ind_id]["value"] is not None:
                r_vals.append(obs_map[ind_id]["value"])
                theta.append(meta_map.get(ind_id, {}).get("label", ind_id))
        if r_vals:
            fig.add_trace(
                go.Scatterpolar(
                    r=r_vals,
                    theta=theta,
                    fill="toself",
                    name=iso3_to_name(iso3),
                )
            )

    fig.update_layout(
        polar=dict(radialaxis=dict(visible=True)),
        title="Multi-Indicator Radar Chart",
        showlegend=True,
        paper_bgcolor="#ffffff",
        font=dict(family="Inter, sans-serif", color="#1e293b"),
    )
    return fig


def build_compare_tab() -> None:
    """Build the country comparison tab inside the current gr.Blocks context."""
    country_choices = all_country_names()

    with gr.Row():
        country_picker = gr.Dropdown(
            label="Countries (select up to 8)",
            choices=country_choices,
            value=_DEFAULT_COUNTRIES,
            multiselect=True,
            max_choices=8,
            scale=2,
        )
        indicator_picker = gr.Dropdown(
            label="Indicator",
            choices=_IND_CHOICES,
            value=_IND_CHOICES[0] if _IND_CHOICES else None,
            interactive=True,
            scale=1,
        )
        compare_btn = gr.Button("📊 Compare", variant="primary", scale=0)

    chart = gr.Plot(label="Comparison Chart")
    with gr.Accordion("Source & methodology", open=False):
        source_md = gr.Markdown("Select an indicator and click Compare to see source details.")

    def run_compare(indicator_id: str, country_names: list[str]):
        fig = _build_comparison_chart(indicator_id, country_names)
        data = api_client.get_compare(indicator_id, [name_to_iso3(n) for n in country_names if name_to_iso3(n)])
        rows = data.get("rows", [])
        if rows:
            src = rows[0]["source_name"]
            url = rows[0]["source_url"]
            ret = rows[0]["retrieved_at"][:10]
            md = f"**Source:** [{src}]({url})\n\n**Retrieved:** {ret}"
        else:
            md = "No data available."
        return fig, md

    compare_btn.click(fn=run_compare, inputs=[indicator_picker, country_picker], outputs=[chart, source_md])
