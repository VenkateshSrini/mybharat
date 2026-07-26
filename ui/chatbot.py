"""Chatbot UI tab — AI assistant, NL search, report card, and predictions.

All data fetched through ui/agent_client.py and ui/api_client.py (HTTP only).
No direct imports of agent/, data/, or ingestion/.
"""
import gradio as gr
import plotly.graph_objects as go
import pandas as pd

from common.countries import name_to_iso3, iso3_to_name
from common.hocon_config import load_indicators
from ui import agent_client, api_client

_IND_CFG = load_indicators()["indicators"]
_IND_CHOICES = list(_IND_CFG.keys())
_CATEGORIES = ["economy", "society", "healthcare", "education", "environment", "governance", "technology", "equality"]

# ── Source badge rendering ────────────────────────────────────────────────────

def _render_sources(sources: list[dict]) -> str:
    """Render source list as a compact Markdown citation block with confidence badges."""
    if not sources:
        return ""
    lines = []
    for s in sources:
        badge = "✅ verified source" if s.get("source_type") == "verified_db" else "🌐 web-sourced"
        name = s.get("source_name", "Unknown")
        url = s.get("source_url", "")
        retrieved = (s.get("retrieved_at") or "")[:10]
        link = f"[{name}]({url})" if url else name
        lines.append(f"- {badge} &nbsp; {link} &nbsp; *(retrieved {retrieved})*")
    return "\n".join(lines)


def _grounding_badge(grounded: bool) -> str:
    return "✅ All figures verified from data sources" if grounded else "⚠️ Answer replaced — could not verify all figures"


# ── History chart for NL search results ───────────────────────────────────────

def _build_nl_chart(history: list[dict], label: str, unit: str) -> go.Figure:
    if not history:
        fig = go.Figure()
        fig.update_layout(title="No historical data available")
        return fig

    years = [h["year"] for h in history]
    values = [h["value"] for h in history]
    src_names = [h["source_name"] for h in history]
    src_urls = [h["source_url"] for h in history]

    fig = go.Figure(
        go.Scatter(
            x=years,
            y=values,
            mode="lines+markers",
            name=label,
            customdata=list(zip(src_names, src_urls)),
            hovertemplate=(
                f"<b>{label}</b><br>Year: %{{x}}<br>Value: %{{y:.3f}} {unit}<br>"
                "Source: %{customdata[0]}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        title=dict(text=f"{label} — India Historical Trend", font=dict(size=15)),
        xaxis_title="Year",
        yaxis_title=f"{label} ({unit})",
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        font=dict(family="Inter, sans-serif", color="#1e293b"),
        margin=dict(l=60, r=20, t=60, b=60),
    )
    return fig


# ── AI Chatbot section ────────────────────────────────────────────────────────

def build_chatbot_section() -> None:
    gr.Markdown("### 🤖 AI Chatbot — Ask about India's global indicators")
    gr.Markdown(
        "The assistant always looks up numbers from the verified database before answering. "
        "Every figure is cited with its source. Ask anything like:\n"
        "- *What is India's HDI score?*\n"
        "- *Compare India and China on CO₂ emissions*\n"
        "- *How has India's literacy rate changed over time?*"
    )

    session_state = gr.State(value=None)  # holds session_id string
    sources_state = gr.State(value=[])    # holds last response sources

    chatbot = gr.Chatbot(
        label="My Bharat Assistant",
        height=420,
    )
    grounding_status = gr.Markdown("")
    sources_md = gr.Markdown("")

    with gr.Row():
        msg_box = gr.Textbox(
            placeholder="Ask about India's rankings, indicators, or comparisons…",
            label="",
            scale=5,
            autofocus=True,
        )
        send_btn = gr.Button("Send ✈", variant="primary", scale=0)
        clear_btn = gr.Button("Clear 🗑", variant="secondary", scale=0)

    def _ensure_session(sid: str | None) -> str:
        if not sid:
            sid = agent_client.create_session()
        return sid

    def respond(message: str, history: list, session_id: str | None):
        if not message.strip():
            return history, session_id, [], "", ""

        session_id = _ensure_session(session_id)
        response = agent_client.send_message(session_id, message)

        answer = response.get("answer", "⚠️ No answer returned.")
        sources = response.get("sources", [])
        grounded = response.get("grounded", False)

        history = history or []
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": answer})

        return (
            history,
            session_id,
            sources,
            _grounding_badge(grounded),
            _render_sources(sources),
        )

    def clear_chat(session_id: str | None):
        # Start a fresh session so history resets
        new_sid = agent_client.create_session()
        return [], new_sid, [], "", ""

    send_btn.click(
        fn=respond,
        inputs=[msg_box, chatbot, session_state],
        outputs=[chatbot, session_state, sources_state, grounding_status, sources_md],
    ).then(lambda: "", outputs=msg_box)

    msg_box.submit(
        fn=respond,
        inputs=[msg_box, chatbot, session_state],
        outputs=[chatbot, session_state, sources_state, grounding_status, sources_md],
    ).then(lambda: "", outputs=msg_box)

    clear_btn.click(
        fn=clear_chat,
        inputs=[session_state],
        outputs=[chatbot, session_state, sources_state, grounding_status, sources_md],
    )


# ── Natural Language Search section ──────────────────────────────────────────

def build_nl_search_section() -> None:
    gr.Markdown("### 🔎 Natural Language Indicator Search")
    gr.Markdown(
        "Type a plain-English phrase and the system resolves it to the matching "
        "indicator and renders its chart — no need to know indicator IDs."
    )

    country_choices = [iso3_to_name(c) or c for c in ["IND", "CHN", "USA", "BRA", "GBR", "DEU", "JPN", "ZAF"]]

    with gr.Row():
        nl_box = gr.Textbox(
            placeholder="e.g. India's innovation ranking, CO2 emissions, Human Development Index…",
            label="Search",
            scale=4,
        )
        nl_country = gr.Dropdown(label="Country", choices=country_choices, value="India", scale=1)
        nl_btn = gr.Button("Search 🔍", variant="primary", scale=0)

    nl_result_label = gr.Markdown("")
    nl_chart = gr.Plot(label="Matched Indicator — Historical Trend")
    nl_source_md = gr.Markdown("")

    def run_nl_search(query: str, country_name: str):
        iso3 = name_to_iso3(country_name) or "IND"
        result = agent_client.nl_search(query, iso3)

        if not result.get("matched"):
            return (
                "❌ No matching indicator found. Try a different phrase.",
                go.Figure(),
                "",
            )

        label = result.get("label", result.get("indicator_id", ""))
        ind_id = result.get("indicator_id", "")
        unit = _IND_CFG.get(ind_id, {}).get("unit", "")
        history = result.get("history", [])

        obs = result.get("observation")
        if obs and obs.get("value") is not None:
            match_line = (
                f"**Matched:** {label} (`{ind_id}`) — "
                f"Latest: **{obs['value']} {unit}** ({obs['year']}) — "
                f"Source: [{obs['source_name']}]({obs['source_url']})"
            )
        else:
            match_line = f"**Matched:** {label} (`{ind_id}`) — No latest data for {iso3}"

        fig = _build_nl_chart(history, label, unit)
        source_md = _render_sources([{
            "source_name": obs["source_name"],
            "source_url": obs["source_url"],
            "source_type": "verified_db",
            "retrieved_at": obs.get("retrieved_at", ""),
        }] if obs else [])

        return match_line, fig, source_md

    nl_btn.click(
        fn=run_nl_search,
        inputs=[nl_box, nl_country],
        outputs=[nl_result_label, nl_chart, nl_source_md],
    )
    nl_box.submit(
        fn=run_nl_search,
        inputs=[nl_box, nl_country],
        outputs=[nl_result_label, nl_chart, nl_source_md],
    )


# ── AI Report Card section ────────────────────────────────────────────────────

def build_report_card_section() -> None:
    gr.Markdown("### 📋 AI-Generated Annual Report Card")
    gr.Markdown(
        "Generates a short narrative summary for all indicators in a category. "
        "Every sentence is grounded in the verified database — the underlying "
        "numbers are shown alongside the narrative so you can verify each claim."
    )

    with gr.Row():
        cat_picker = gr.Dropdown(label="Category", choices=_CATEGORIES, value="economy", scale=1)
        rc_country = gr.Dropdown(
            label="Country", choices=["IND", "CHN", "USA", "BRA", "GBR"], value="IND", scale=1,
        )
        rc_btn = gr.Button("Generate Report Card 📝", variant="primary", scale=0)

    rc_narrative = gr.Markdown("*Click 'Generate Report Card' to create a narrative.*")
    rc_table = gr.Dataframe(
        headers=["Indicator", "Value", "Unit", "Year", "Source"],
        datatype=["str", "number", "str", "number", "str"],
        label="Underlying data (verify every claim above against these numbers)",
        interactive=False,
    )
    rc_source_md = gr.Markdown("")

    def run_report_card(category: str, iso3: str):
        data = agent_client.get_report_card(category, iso3)
        if not data:
            return "⚠️ Report card generation failed.", pd.DataFrame(), ""

        narrative = data.get("narrative", "No narrative generated.")
        obs_list = data.get("observations", [])
        df = pd.DataFrame([{
            "Indicator": _IND_CFG.get(o["indicator_id"], {}).get("label", o["indicator_id"]),
            "Value": o.get("value"),
            "Unit": _IND_CFG.get(o["indicator_id"], {}).get("unit", ""),
            "Year": o.get("year"),
            "Source": o.get("source_name", ""),
        } for o in obs_list if o.get("value") is not None])

        sources = [{
            "source_name": o.get("source_name", ""),
            "source_url": o.get("source_url", ""),
            "source_type": "verified_db",
            "retrieved_at": o.get("retrieved_at", ""),
        } for o in obs_list]
        source_md = _render_sources(sources[:5])  # top 5 distinct sources

        return narrative, df, source_md

    rc_btn.click(
        fn=run_report_card,
        inputs=[cat_picker, rc_country],
        outputs=[rc_narrative, rc_table, rc_source_md],
    )


# ── Ranking Prediction section ────────────────────────────────────────────────

def build_prediction_section() -> None:
    gr.Markdown("### 📈 Ranking / Trend Prediction")
    gr.Markdown(
        "Uses **linear trend extrapolation (numpy polyfit)** on the verified database — "
        "the LLM only writes the caveat-laden narrative. The predicted number is "
        "computed deterministically, not generated by the AI."
    )

    with gr.Row():
        pred_indicator = gr.Dropdown(
            label="Indicator", choices=_IND_CHOICES,
            value=_IND_CHOICES[0] if _IND_CHOICES else None, scale=2,
        )
        pred_country = gr.Dropdown(
            label="Country", choices=["IND", "CHN", "USA", "BRA", "GBR"], value="IND", scale=1,
        )
        pred_btn = gr.Button("Predict 🔮", variant="primary", scale=0)

    pred_result = gr.Markdown("*Select an indicator and click 'Predict'.*")
    pred_source = gr.Markdown("")

    def run_prediction(indicator_id: str, iso3: str):
        data = agent_client.get_prediction(indicator_id, iso3)
        if not data or not data.get("predicted_value"):
            return "⚠️ Not enough data for a prediction.", ""

        ind_meta = _IND_CFG.get(indicator_id, {})
        label = ind_meta.get("label", indicator_id)
        unit = ind_meta.get("unit", "")
        method = "Linear trend extrapolation (numpy.polyfit degree 1)"

        result_md = (
            f"**{label}** in **{iso3}**\n\n"
            f"- Last known: **{data['last_known_value']} {unit}** ({data['last_known_year']})\n"
            f"- Predicted for **{data['predicted_year']}**: **{data['predicted_value']} {unit}**\n"
            f"- Method: *{method}*\n\n"
            f"**AI Narrative:**\n{data.get('narrative', '')}"
        )
        source_md = _render_sources([{
            "source_name": data.get("source_name", ""),
            "source_url": data.get("source_url", ""),
            "source_type": "verified_db",
            "retrieved_at": "",
        }])
        return result_md, source_md

    pred_btn.click(
        fn=run_prediction,
        inputs=[pred_indicator, pred_country],
        outputs=[pred_result, pred_source],
    )


# ── Main entry point ──────────────────────────────────────────────────────────

def build_chatbot_tab() -> None:
    """Build all chatbot sections inside the current gr.Blocks context."""
    build_chatbot_section()
    gr.HTML("<hr style='margin:24px 0;border-color:#e2e8f0'>")
    build_nl_search_section()
    gr.HTML("<hr style='margin:24px 0;border-color:#e2e8f0'>")
    build_report_card_section()
    gr.HTML("<hr style='margin:24px 0;border-color:#e2e8f0'>")
    build_prediction_section()
