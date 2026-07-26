"""My Bharat — FastAPI + Gradio single-process entrypoint.

Architecture:
  - FastAPI app hosts all /api/* routes
  - Gradio Blocks UI is mounted at "/" via gradio.mount_gradio_app
  - One process, one port (7860), no subprocess management
  - Initialises the SQLite snapshot on first boot so the Space works
    immediately even if outbound network is slow/blocked
"""
# load_dotenv MUST be called before any other import that reads os.environ.
# override=False means Docker -e / --env-file values already in os.environ
# are never overwritten — .env only fills in variables that are absent.
from dotenv import load_dotenv
load_dotenv(override=False)

import logging
import warnings
import os

import gradio as gr
from fastapi import FastAPI

from api.routes import router
from data.db import init_db
from ui.theme import MY_BHARAT_THEME, CARD_CSS
from ui.dashboard import build_dashboard_tab
from ui.compare import build_compare_tab
from ui.worldmap import build_worldmap_tab
from ui.explorer import build_explorer_tab, build_sources_section
from ui.chatbot import build_chatbot_tab

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── FastAPI app ──────────────────────────────────────────────────────────────

fastapi_app = FastAPI(
    title="My Bharat API",
    description="Global progress dashboard for India — Phase 1 data API",
    version="1.0.0",
)
fastapi_app.include_router(router)

# Ensure DB schema exists (no-op if already present)
init_db()

# ── Gradio UI ────────────────────────────────────────────────────────────────

_HEADER_HTML = """
<div class="page-header">
  <h1>🌍 My Bharat</h1>
  <p>A global progress dashboard for India — Phase 2 with AI Agent &nbsp;|&nbsp;
     Real data, verified sources, full attribution</p>
</div>
"""

# Suppress Gradio 6.x deprecation warning about theme/css moving to launch()
# since we use mount_gradio_app (not launch) — functionality is unaffected.
with warnings.catch_warnings():
    warnings.simplefilter("ignore", UserWarning)
    with gr.Blocks(
        theme=MY_BHARAT_THEME,
        title="My Bharat 🌍",
        css=CARD_CSS,
    ) as gradio_ui:
        gr.HTML(_HEADER_HTML)

        with gr.Tabs():
            with gr.Tab("🇮🇳 India Dashboard"):
                build_dashboard_tab()

            with gr.Tab("📊 Country Comparison"):
                build_compare_tab()

            with gr.Tab("🗺️ World Map"):
                build_worldmap_tab()

            with gr.Tab("🔍 Explorer & Trends"):
                build_explorer_tab()

            with gr.Tab("🤖 AI Chatbot"):
                build_chatbot_tab()

            with gr.Tab("📄 Data Sources"):
                build_sources_section()

# Mount Gradio onto FastAPI — one process, one port, no subprocess
app = gr.mount_gradio_app(fastapi_app, gradio_ui, path="/")

# ── Entrypoint ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=7860)
