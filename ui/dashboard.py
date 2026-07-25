"""India global dashboard tab — KPI cards grouped by category.

All data is fetched exclusively through ui/api_client.py (HTTP).
No direct imports of data/db.py or ingestion modules.
"""
import gradio as gr
from common.formatting import format_number, trend_arrow
from common.countries import iso3_to_name
from ui import api_client

_CATEGORY_ORDER = [
    ("economy", "💰 Economy"),
    ("society", "👥 Society"),
    ("healthcare", "🏥 Healthcare"),
    ("education", "📚 Education"),
    ("environment", "🌿 Environment"),
    ("governance", "⚖️ Governance"),
    ("technology", "💻 Technology"),
    ("equality", "⚖️ Equality"),
]


def _make_kpi_card(obs: dict, meta: dict) -> str:
    label = meta.get("label", obs["indicator_id"])
    unit = meta.get("unit", "")
    hib = meta.get("higher_is_better")
    value = obs.get("value")
    year = obs.get("year", "")
    source_name = obs.get("source_name", "")
    source_url = obs.get("source_url", "#")
    retrieved_at = obs.get("retrieved_at", "")[:10]

    formatted_val = format_number(value, unit="")
    trend = "—"

    source_html = (
        f'<div class="kpi-source">ⓘ '
        f'<a href="{source_url}" target="_blank" rel="noopener" '
        f'   title="Source: {source_name} | Retrieved: {retrieved_at}">'
        f"{source_name}</a></div>"
    )

    return f"""
<div class="kpi-card">
  <div class="kpi-label">{label}</div>
  <div class="kpi-value">{formatted_val}</div>
  <div class="kpi-unit">{unit}</div>
  <div class="kpi-year">Year: {year}</div>
  {source_html}
</div>"""


def _build_dashboard_html(iso3: str) -> str:
    indicators_list = api_client.get_indicators()
    meta_map = {ind["id"]: ind for ind in indicators_list}

    country_data = api_client.get_country_latest(iso3)
    obs_map = {o["indicator_id"]: o for o in country_data.get("observations", [])}

    country_name = iso3_to_name(iso3)
    if not obs_map:
        return f"<p style='color:#64748b;padding:20px'>No data available for <b>{country_name}</b>. Try running a data refresh.</p>"

    html_parts: list[str] = []

    for cat_key, cat_label in _CATEGORY_ORDER:
        cat_indicators = [
            ind for ind in indicators_list if ind["category"] == cat_key
        ]
        cat_obs = [obs_map[ind["id"]] for ind in cat_indicators if ind["id"] in obs_map]
        if not cat_obs:
            continue

        html_parts.append(f'<div class="category-header">{cat_label}</div>')
        html_parts.append('<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px;margin-bottom:8px">')
        for obs in cat_obs:
            meta = meta_map.get(obs["indicator_id"], {})
            html_parts.append(_make_kpi_card(obs, meta))
        html_parts.append("</div>")

    return "\n".join(html_parts)


def build_dashboard_tab() -> None:
    """Build the India global dashboard tab inside the current gr.Blocks context."""
    with gr.Row():
        iso3_input = gr.Dropdown(
            label="Country",
            choices=["IND", "CHN", "USA", "BRA", "GBR", "DEU", "JPN", "FRA"],
            value="IND",
            interactive=True,
        )
        refresh_btn = gr.Button("🔄 Load / Refresh", variant="primary", scale=0)

    dashboard_html = gr.HTML(value="<p style='color:#64748b;padding:20px'>Select a country and click Load.</p>")

    def load(iso3: str) -> str:
        return _build_dashboard_html(iso3)

    refresh_btn.click(fn=load, inputs=[iso3_input], outputs=[dashboard_html])
    iso3_input.change(fn=load, inputs=[iso3_input], outputs=[dashboard_html])
