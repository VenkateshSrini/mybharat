"""Explorer tab — historical trends, category explorer, search, and data sources.

All data fetched through ui/api_client.py (HTTP only).
Indicator choices loaded from HOCON at build time (no HTTP at build).
"""
import gradio as gr
import plotly.graph_objects as go
import pandas as pd

from common.countries import all_country_names, name_to_iso3, iso3_to_name
from common.hocon_config import load_indicators
from ui import api_client

# Load indicator list from config at build time — avoids HTTP call before server is up
_IND_CFG = load_indicators()["indicators"]
_IND_CHOICES = list(_IND_CFG.keys())


# ── Historical Trend Analysis ──────────────────────────────────────────────

def _build_trend_chart(indicator_id: str, country_names: list[str]) -> go.Figure:
    if not indicator_id or not country_names:
        fig = go.Figure()
        fig.update_layout(title="Select an indicator and at least one country")
        return fig

    ind_cfg = _IND_CFG.get(indicator_id, {})
    label = ind_cfg.get("label", indicator_id)
    unit = ind_cfg.get("unit", "")

    fig = go.Figure()
    source_info: list[str] = []

    for name in country_names:
        iso3 = name_to_iso3(name)
        if not iso3:
            continue
        data = api_client.get_history(indicator_id, iso3)
        series = data.get("series", [])
        if not series:
            continue

        years = [s["year"] for s in series]
        values = [s["value"] for s in series]
        src_names = [s["source_name"] for s in series]
        src_urls = [s["source_url"] for s in series]

        if src_names:
            source_info.append(f"[{src_names[0]}]({src_urls[0]})")

        fig.add_trace(
            go.Scatter(
                x=years,
                y=values,
                mode="lines+markers",
                name=iso3_to_name(iso3),
                customdata=list(zip(src_names, src_urls)),
                hovertemplate=(
                    f"<b>{iso3_to_name(iso3)}</b><br>"
                    f"Year: %{{x}}<br>"
                    f"{label}: %{{y:.2f}} {unit}<br>"
                    "Source: %{customdata[0]}<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        title=dict(text=f"{label} — Historical Trend", font=dict(size=16)),
        xaxis_title="Year",
        yaxis_title=f"{label} ({unit})",
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        font=dict(family="Inter, sans-serif", color="#1e293b"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=60, r=20, t=80, b=60),
    )
    return fig


def build_trends_section() -> None:
    gr.Markdown("### 📈 Historical Trend Analysis")
    country_choices = all_country_names()

    with gr.Row():
        trend_indicator = gr.Dropdown(
            label="Indicator", choices=_IND_CHOICES,
            value=_IND_CHOICES[0] if _IND_CHOICES else None, scale=2,
        )
        trend_countries = gr.Dropdown(
            label="Countries", choices=country_choices,
            value=["India", "China", "United States"], multiselect=True, max_choices=6, scale=2,
        )
        trend_btn = gr.Button("📈 Plot Trend", variant="primary", scale=0)

    trend_plot = gr.Plot(label="Trend Chart")
    with gr.Accordion("Source & methodology", open=False):
        trend_source_md = gr.Markdown("Source details will appear here.")

    def run_trend(indicator_id: str, country_names: list[str]):
        fig = _build_trend_chart(indicator_id, country_names)
        # collect source from first available series
        for name in (country_names or []):
            iso3 = name_to_iso3(name)
            if not iso3:
                continue
            data = api_client.get_history(indicator_id, iso3)
            series = data.get("series", [])
            if series:
                src = series[0]["source_name"]
                url = series[0]["source_url"]
                ret = series[0]["retrieved_at"][:10]
                return fig, f"**Source:** [{src}]({url})\n\n**Retrieved:** {ret}"
        return fig, "No data available."

    trend_btn.click(fn=run_trend, inputs=[trend_indicator, trend_countries], outputs=[trend_plot, trend_source_md])


# ── Category / Ranking Explorer ────────────────────────────────────────────

_CATEGORIES = ["economy", "society", "healthcare", "education", "environment", "governance", "technology", "equality"]


def build_category_explorer_section() -> None:
    gr.Markdown("### 🔍 Category-wise Ranking Explorer")

    with gr.Row():
        cat_picker = gr.Dropdown(
            label="Category", choices=_CATEGORIES, value="economy", scale=1,
        )
        explorer_ind = gr.Dropdown(
            label="Indicator (for cross-country ranking)", choices=_IND_CHOICES,
            value=_IND_CHOICES[0] if _IND_CHOICES else None, scale=2,
        )
        explorer_btn = gr.Button("🔍 Show Rankings", variant="primary", scale=0)

    ranking_df = gr.Dataframe(
        headers=["Country", "Year", "Value", "Source"],
        datatype=["str", "number", "number", "str"],
        label="Country Rankings (sorted by value)",
        interactive=False,
    )

    def load_rankings(indicator_id: str):
        data = api_client.get_worldmap(indicator_id)
        rows = data.get("rows", [])
        if not rows:
            return pd.DataFrame(columns=["Country", "Year", "Value", "Source"])
        ind_cfg = _IND_CFG.get(indicator_id, {})
        hib = ind_cfg.get("higher_is_better", True)
        df = pd.DataFrame([{
            "Country": iso3_to_name(r["country_iso3"]),
            "Year": r["year"],
            "Value": round(r["value"], 3) if r["value"] is not None else None,
            "Source": r["source_name"],
        } for r in rows if r["value"] is not None])
        if not df.empty:
            df = df.sort_values("Value", ascending=(not hib)).reset_index(drop=True)
        return df

    explorer_btn.click(fn=load_rankings, inputs=[explorer_ind], outputs=[ranking_df])


# ── Search & Filter ────────────────────────────────────────────────────────

def build_search_section() -> None:
    gr.Markdown("### 🔎 Search & Filter Indicators")
    with gr.Row():
        search_box = gr.Textbox(label="Search by label or category", placeholder="e.g. health, GDP, environment…", scale=3)
        search_btn = gr.Button("Search", variant="secondary", scale=0)

    search_results = gr.Dataframe(
        headers=["ID", "Label", "Category", "Unit", "Source"],
        datatype=["str", "str", "str", "str", "str"],
        label="Matching Indicators",
        interactive=False,
    )

    def run_search(query: str):
        q = query.lower().strip()
        matches = [
            {"id": k, **v}
            for k, v in _IND_CFG.items()
            if not q or q in v.get("label", "").lower() or q in v.get("category", "").lower() or q in k.lower()
        ]
        return pd.DataFrame([{
            "ID": m["id"],
            "Label": m.get("label", ""),
            "Category": m.get("category", ""),
            "Unit": m.get("unit", ""),
            "Source": m.get("source", ""),
        } for m in matches])

    search_btn.click(fn=run_search, inputs=[search_box], outputs=[search_results])
    search_box.submit(fn=run_search, inputs=[search_box], outputs=[search_results])


# ── Data Sources page ──────────────────────────────────────────────────────

def build_sources_section() -> None:
    gr.Markdown("### 📄 Data Sources")
    gr.Markdown(
        "Every number in this dashboard is sourced from one of the following verified, "
        "no-auth-required, publicly auditable data providers."
    )
    refresh_sources_btn = gr.Button("Load Data Sources", variant="secondary")
    sources_df = gr.Dataframe(
        headers=["Source Name", "Source URL"],
        datatype=["str", "str"],
        label="Active data sources",
        interactive=False,
    )

    def load_sources():
        sources = api_client.get_sources()
        return pd.DataFrame([{"Source Name": s["source_name"], "Source URL": s["source_url"]} for s in sources])

    refresh_sources_btn.click(fn=load_sources, outputs=[sources_df])


# ── Main entry point ───────────────────────────────────────────────────────

def build_explorer_tab() -> None:
    """Build all explorer sections inside the current gr.Blocks context."""
    build_trends_section()
    gr.HTML("<hr style='margin:24px 0;border-color:#e2e8f0'>")
    build_category_explorer_section()
    gr.HTML("<hr style='margin:24px 0;border-color:#e2e8f0'>")
    build_search_section()
