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

**A global progress dashboard for India** — Phase 2 of the "Let's Code Development Challenge 2026".

Real, verifiable, source-cited numeric data with an AI chatbot layer that enforces grounding — every number the AI states is traced to a tool call against the verified database.

## Features

### Phase 1 — Dashboard
- 🇮🇳 **India Global Dashboard** — KPI cards grouped by category (Economy, Society, Healthcare, Education, Environment, Governance, Technology, Equality), each linked to its source
- 📊 **Country Comparison** — grouped bar chart comparing up to 8 countries on any indicator
- 🗺️ **Interactive World Map** — Plotly choropleth for any indicator, India highlighted
- 📈 **Historical Trend Analysis** — line charts over time per indicator / country
- 🔍 **Category & Ranking Explorer** — searchable, sortable cross-country ranking table
- 📄 **Data Sources** — full citation page for all datasets used

### Phase 2 — AI Agent
- 🤖 **AI Chatbot** — multi-turn assistant that always calls a tool before stating a number; every answer shows inline source badges (✅ verified source / 🌐 web-sourced)
- 🔎 **Natural Language Search** — type "India's innovation ranking" and get the matched chart, not a text answer
- 📋 **AI Report Card** — one-click narrative summary for any indicator category, grounded in the verified DB
- 📈 **Ranking Predictions** — linear trend extrapolation (numpy polyfit); the AI only writes the caveat narrative, never the number
- 🛡️ **Grounding guardrail** — any number in an AI answer that wasn't returned by a tool call this turn is automatically replaced with a safe refusal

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
                            load_dotenv(override=False) is the very first call
common/
  hocon_config.py         ← shared HOCON loaders (one function per file)
  countries.py            ← ISO3 ↔ display name helpers
  formatting.py           ← number/unit formatting
  llm_factory.py          ← ONE place a chat client is constructed (Phase 2)
config/
  sources.hocon           ← trusted_web_domains + trusted_news_domains allowlists
  indicators.hocon        ← 37 indicators with labels, units, source codes
ingestion/                ← worldbank.py · who_gho.py · owid.py · pipeline.py
data/
  db.py                   ← SQLite read/write helpers
  snapshot/my_bharat.db   ← pre-populated database (git-ignored if regenerated)
  deferred_indicators.md  ← indicators served via restricted web search
agent/                    ← Phase 2 AI layer (never imported by ui/)
  tools.py                ← 5 tool functions (get_indicator_value, history, compare, search, web)
  chat_agent.py           ← ONE place Agent is constructed (build_agent())
  grounding.py            ← ContextVar-based grounding guardrail
api/
  routes.py               ← FastAPI routers (Phase 1 + Phase 2 /chat /nl_search /predict)
  schemas.py              ← Pydantic models for all responses
ui/
  api_client.py           ← HTTP client for Phase 1 data endpoints
  agent_client.py         ← HTTP client for Phase 2 agent endpoints (Phase 2)
  dashboard.py · compare.py · worldmap.py · explorer.py · chatbot.py · theme.py
scripts/
  refresh_data.py         ← CLI to regenerate the snapshot
tests/
  test_ingestion.py · test_api.py
```

---

## Quick start — local development

### 1. Prerequisites

- Python 3.11+ (3.14 recommended — see `.python-version`)
- [uv](https://docs.astral.sh/uv/getting-started/installation/) for local dev, or plain `pip` inside Docker
- A **Gemini API key** (free tier at [aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey)) — or an OpenAI / Anthropic key if you prefer

### 2. Install dependencies (uv)

```bash
uv sync
```

This reads `pyproject.toml` and installs all dependencies into a managed virtual environment.

> **Docker / pip users:** `pip install --pre agent-framework-anthropic && pip install -r requirements.txt`

### 3. Set up environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in at minimum your LLM key. The default provider is **Gemini**:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key-from-aistudio
```

Other supported providers:

| Provider | Key variable | Free tier |
|---|---|---|
| Gemini (default) | `GEMINI_API_KEY` | ✅ Yes — [AI Studio](https://aistudio.google.com/app/apikey) |
| OpenAI | `OPENAI_API_KEY` | ❌ Paid |
| Anthropic | `ANTHROPIC_API_KEY` | ❌ Paid |

Optional — enable the restricted web search fallback (for deferred indicators):

```env
SEARCH_PROVIDER_API_KEY=your-tavily-key   # get one free at https://tavily.com
```

Optional — protect the `/api/refresh` endpoint:

```env
REFRESH_TOKEN=some-secret-token
```

> **Never commit `.env`** — it is in `.gitignore`. Pass secrets to Docker at runtime (see below).

### 4. Populate the data snapshot

```bash
uv run python -m scripts.refresh_data --iso3 IND   # quick — India only (~30 sec)
# or
uv run python -m scripts.refresh_data               # full — all countries (~5-10 min)
```

### 5. Start the server

```bash
uv run python app.py
```

Open **http://localhost:7860** in your browser.

### 6. Smoke-test the AI chatbot

In the **🤖 AI Chatbot** tab, ask:

> *What is India's rank on the Human Development Index?*

A correct response cites a real number with a visible **✅ verified source** badge. If you see a ⚠️ badge or a refusal message, check that your `GEMINI_API_KEY` is set and valid.

---

## Running with Docker

### Build

```bash
docker build -t my-bharat:latest .
```

### Run (pass secrets at runtime — never bake them into the image)

```bash
docker run --rm -p 7860:7860 --env-file .env my-bharat:latest
```

Or pass individual variables:

```bash
docker run --rm -p 7860:7860 \
  -e LLM_PROVIDER=gemini \
  -e GEMINI_API_KEY=your-key \
  my-bharat:latest
```

Open **http://localhost:7860**.

> Docker-injected env vars always win over `.env` because `load_dotenv(override=False)` never overwrites a variable already present in `os.environ`.

---

## Refresh data on demand

```bash
# Full refresh (all countries, all indicators)
uv run python -m scripts.refresh_data

# Quick smoke-test refresh (India only)
uv run python -m scripts.refresh_data --iso3 IND

# Via HTTP API (requires REFRESH_TOKEN env var if set)
curl -X POST http://localhost:7860/api/refresh \
     -H "X-Refresh-Token: $REFRESH_TOKEN"
```

---

## API reference (Phase 2 endpoints)

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/chat/session` | Create a new chat session → returns `{session_id}` |
| `POST` | `/api/chat` | Send `{session_id, message}` → returns `{answer, sources, grounded}` |
| `POST` | `/api/nl_search` | Send `{query, country_iso3}` → returns matched indicator + data |
| `GET` | `/api/report_card/{category}?iso3=IND` | AI-generated narrative + underlying observations |
| `GET` | `/api/predict/{indicator_id}/{iso3}` | Linear trend extrapolation + AI narrative |

All Phase 1 endpoints (`/api/indicators`, `/api/country/{iso3}`, `/api/history/…`, `/api/compare`, `/api/worldmap/…`, `/api/category/…`, `/api/sources`) are unchanged.

---

## Running tests

```bash
uv run python -m pytest tests/ -q
```

All 15 tests cover Phase 1 ingestion and API routes; they run without any API keys.

---

## Switching LLM provider

Change `LLM_PROVIDER` and the matching key in `.env` — no code changes needed:

```env
# Use Claude instead of Gemini
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
# LLM_MODEL=claude-haiku-4-5   # optional override; default is claude-haiku-4-5

# Use GPT-4o-mini instead
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
# LLM_MODEL=gpt-4o-mini        # optional override; default is gpt-4o-mini
```

Cost-efficient defaults per provider (used when `LLM_MODEL` is unset):

| Provider | Default model |
|---|---|
| Gemini | `gemini-2.5-flash` |
| OpenAI | `gpt-4o-mini` |
| Anthropic | `claude-haiku-4-5` |

---

## Deploy to Hugging Face Spaces

```python
from huggingface_hub import HfApi, create_repo

api = HfApi()
create_repo(repo_id="my-bharat", repo_type="space", space_sdk="docker", exist_ok=True)
api.upload_folder(
    folder_path=".",
    repo_id="my-bharat",
    repo_type="space",
    ignore_patterns=[".git*", "__pycache__/*", "*.pyc", "tests/*", ".env"],
)
```

Requires `HF_TOKEN` with write access in your environment.
If unavailable, run: `huggingface-cli login` then push with `git push`.

Set secrets in the Space's **Settings → Repository secrets** panel — do not commit `.env` or pass keys via `ignore_patterns`.

