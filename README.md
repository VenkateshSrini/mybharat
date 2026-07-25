---
title: My Bharat
emoji: 🌍
colorFrom: orange
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

# My Bharat 🌍

**A global progress dashboard for India** — Phase 1 of the "Let's Code Development Challenge 2026".

Real, verifiable, source-cited numeric data flowing end-to-end through a clean API and a visually strong UI.

## Features

- 🇮🇳 **India Global Dashboard** — KPI cards grouped by category (Economy, Society, Healthcare, Education, Environment, Governance, Technology, Equality), each linked to its source
- 📊 **Country Comparison** — grouped bar chart comparing up to 8 countries on any indicator
- 🗺️ **Interactive World Map** — Plotly choropleth for any indicator, India highlighted
- 📈 **Historical Trend Analysis** — line charts over time per indicator / country
- 🔍 **Category & Ranking Explorer** — searchable, sortable cross-country ranking table
- 📄 **Data Sources** — full citation page for all datasets used

## Data Sources

| Source | Type | Coverage |
|--------|------|----------|
| [World Bank WDI](https://databank.worldbank.org/source/world-development-indicators) | REST JSON | Macro, economic, social, health, environment |
| [WHO Global Health Observatory](https://www.who.int/data/gho) | OData | Healthcare, UHC index, life expectancy |
| [Our World in Data](https://ourworldindata.org) | CSV + metadata | HDI, happiness, CPI, democracy, gender gap |

Every data point carries `source_name`, `source_url`, and `retrieved_at`.

## Architecture

```
app.py                    ← FastAPI + Gradio (single process, port 7860)
common/                   ← shared helpers (hocon_config, countries, formatting)
config/                   ← sources.hocon + indicators.hocon (37 indicators)
ingestion/                ← worldbank.py · who_gho.py · owid.py · pipeline.py
data/                     ← db.py (SQLite) + snapshot/my_bharat.db
api/                      ← routes.py · schemas.py  (FastAPI routers only)
ui/                       ← api_client.py · dashboard · compare · worldmap · explorer
scripts/                  ← refresh_data.py (CLI to regenerate snapshot)
tests/                    ← test_ingestion.py · test_api.py
```

## Running locally

```bash
# Install dependencies
uv sync

# Populate the data snapshot (~5-10 min, fetches all countries)
uv run python -m scripts.refresh_data

# Start the server
uv run python app.py
# → open http://localhost:7860
```

## Refresh data on demand

```bash
# Full refresh (all countries, all indicators)
uv run python -m scripts.refresh_data

# Quick smoke-test refresh (India only)
uv run python -m scripts.refresh_data --iso3 IND

# Via API (requires REFRESH_TOKEN env var)
curl -X POST http://localhost:7860/api/refresh \
     -H "X-Refresh-Token: $REFRESH_TOKEN"
```

## Deploy to Hugging Face Spaces

```python
from huggingface_hub import HfApi, create_repo

api = HfApi()
create_repo(repo_id="my-bharat", repo_type="space", space_sdk="docker", exist_ok=True)
api.upload_folder(
    folder_path=".",
    repo_id="my-bharat",
    repo_type="space",
    ignore_patterns=[".git*", "__pycache__/*", "*.pyc", "tests/*"],
)
```

Requires `HF_TOKEN` with write access in your environment.
If unavailable, run: `huggingface-cli login` then push with `git push`.
