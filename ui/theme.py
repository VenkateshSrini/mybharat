"""Custom Gradio Theme — India-inspired palette, clean and professional."""
import gradio as gr

# Primary: deep saffron accent used sparingly; neutral palette for body
MY_BHARAT_THEME = gr.themes.Base(
    primary_hue=gr.themes.colors.orange,
    secondary_hue=gr.themes.colors.slate,
    neutral_hue=gr.themes.colors.gray,
    font=[gr.themes.GoogleFont("Inter"), "ui-sans-serif", "system-ui", "sans-serif"],
    font_mono=[gr.themes.GoogleFont("JetBrains Mono"), "ui-monospace", "monospace"],
).set(
    # backgrounds
    body_background_fill="#f8f9fa",
    block_background_fill="#ffffff",
    panel_background_fill="#ffffff",
    # borders
    block_border_width="1px",
    block_border_color="#e2e8f0",
    # text
    body_text_color="#1e293b",
    body_text_color_subdued="#64748b",
    # buttons
    button_primary_background_fill="#e05c1a",
    button_primary_background_fill_hover="#c74e14",
    button_primary_text_color="#ffffff",
    button_secondary_background_fill="#f1f5f9",
    button_secondary_background_fill_hover="#e2e8f0",
    button_secondary_text_color="#1e293b",
    # inputs
    input_background_fill="#f8fafc",
    input_border_color="#cbd5e1",
    # shadows
    block_shadow="0 1px 3px 0 rgb(0 0 0 / 0.1)",
)

CARD_CSS = """
.kpi-card {
    background: #fff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 20px 24px;
    box-shadow: 0 1px 3px rgb(0 0 0 / 0.08);
    transition: box-shadow 0.2s;
}
.kpi-card:hover { box-shadow: 0 4px 12px rgb(0 0 0 / 0.12); }
.kpi-value   { font-size: 2rem; font-weight: 700; color: #1e293b; line-height: 1.2; }
.kpi-label   { font-size: 0.85rem; font-weight: 500; color: #64748b; margin-bottom: 6px; }
.kpi-unit    { font-size: 0.75rem; color: #94a3b8; }
.kpi-trend   { font-size: 0.9rem; margin-top: 8px; }
.kpi-year    { font-size: 0.75rem; color: #94a3b8; margin-top: 4px; }
.kpi-source  { font-size: 0.7rem; color: #94a3b8; margin-top: 8px; }
.kpi-source a { color: #e05c1a; text-decoration: none; }
.kpi-source a:hover { text-decoration: underline; }
.category-header {
    font-size: 1.1rem; font-weight: 600; color: #1e293b;
    border-left: 4px solid #e05c1a; padding-left: 10px;
    margin: 18px 0 10px;
}
.page-header {
    background: linear-gradient(135deg, #1e293b 0%, #334155 100%);
    color: #fff; border-radius: 12px; padding: 28px 32px; margin-bottom: 24px;
}
.page-header h1 { font-size: 2rem; font-weight: 700; margin: 0 0 6px; }
.page-header p  { font-size: 1rem; color: #cbd5e1; margin: 0; }
"""
