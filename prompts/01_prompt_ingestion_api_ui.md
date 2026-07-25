# Prompt 1 — Build "My Bharat": deterministic data layer, FastAPI, Gradio UI, deploy to Hugging Face Spaces

## How to run this prompt
Use this in **GitHub Copilot Chat, Agent Mode, with Claude Sonnet 4.6 selected**, inside VS Code with the empty (or existing) `my-bharat` project folder open as the workspace — agent mode needs a real workspace to create/edit files and run terminal commands in, it won't work well from a blank chat with no folder open. Paste this whole file as your first message.

A few things that make this combo work better in practice:
- **Work in one continuous agent session for the whole file if you can** — the ground rules and build order below are written to be executed top-to-bottom without you re-explaining context each time. If the session does get interrupted, your next message should just be "continue from where you left off, re-check `data/snapshot/*.sqlite` and the repo structure before doing anything else" — Claude is good at reading existing files to reorient rather than needing the whole prompt repeated.
- **Let it use its tools, not just print code blocks.** Agent mode has terminal access — explicitly tell it "run the smoke test after writing each ingestion module, show me the output" if it starts just writing files without executing them. The Build Order section at the end is written as a sequence of verify-then-proceed steps for exactly this reason; don't let it skip the verification and batch everything to the end.
- **Expect and approve tool-use confirmation prompts.** VS Code will ask you to approve terminal commands and sometimes file edits outside the workspace the first few times in a session — approve the ones that match what this prompt asked for (running Python scripts, `pip install`, `docker build`, `huggingface_hub` calls). Don't rubber-stamp anything that touches files or commands outside this project.
- **Commit to git after each numbered step in the Build Order.** This gives you real checkpoints to roll back to if a later step goes sideways, and it's what lets you cleanly hand a finished, working repo to the Prompt-2 session later instead of a half-finished one.
- If Copilot's agent mode has a turn/tool-call budget and stalls partway through a long step (e.g. mid-way through writing all ~40 indicators into `indicators.hocon`), just say "continue" — don't restart the whole prompt.

---

You are building **My Bharat**, a global progress dashboard for India, for the "Let's Code Development Challenge 2026". This is PHASE 1 only: get real, verifiable, source-cited numeric data flowing end to end through a clean API and a visually strong UI. Do not add any LLM/agent/chatbot code in this phase — that comes in Prompt 2. Prioritize correctness and source attribution over indicator coverage: a smaller set of indicators with accurate, cited, cross-checkable numbers beats a large set of guessed ones.

## Ground rules (read first)

1. **Never invent an API endpoint, field name, or indicator code.** Every source integration below has been verified. If you need an indicator not listed here, either (a) find it inside one of the three verified sources below by browsing their real indicator/slug catalogs at build time, or (b) add it to `data/deferred_indicators.md` for Phase 2 instead of guessing a URL.
2. **Every data point stored must carry**: `source_name`, `source_url`, `retrieved_at` (UTC timestamp), and the source's own last-updated date if available. The UI must never show a number without showing where it came from.
3. **Do not depend on live network access at request time.** Hugging Face Spaces free tier has no reliable cron/always-on background jobs. Fetch data at build/startup time, persist it to a committed snapshot (SQLite file or Parquet/CSV in `data/snapshot/`), and serve from that snapshot. Provide a manual `POST /api/refresh` endpoint (and a `scripts/refresh_data.py` you can run locally) to regenerate the snapshot on demand. Ship the repo with the snapshot already populated so the Space works immediately on first boot even if outbound network calls from the Space are slow or blocked.
4. Country comparisons must work for **any** country, not just India — the data model should be country-agnostic; India is just the default view.
5. **KISS and DRY, enforced through strict layering.** Four layers, one direction of dependency only — `ingestion` → `data` → `api` → `ui`. A lower layer never imports from a higher one (e.g. `data/db.py` must never import anything from `ui/` or `api/`). Shared logic that more than one layer needs (HOCON loading helpers, the country ISO3 list, date/number formatting) goes in one `common/` module and is imported from there — never copy-pasted between `ui/` and `api/`. Don't add abstraction, config options, or design patterns you don't need yet (no speculative plugin systems, no premature multi-agent orchestration in this phase) — a straightforward function beats a clever framework every time the task doesn't demand it.
6. **The `ui/` layer talks to the `api/` layer only over HTTP, never by importing `data/db.py` or `ingestion/*` directly** — even though both run in the same container today. Use a small `ui/api_client.py` (via `httpx` or `requests`) that reads the API base URL from an environment variable (`API_BASE_URL`, defaulting to `http://localhost:7860` for the co-hosted setup). This is the one rule that keeps "split UI and API into two separately hosted services later" a config change instead of a rewrite — treat it as non-negotiable even though it's slightly more code than a direct import today.
7. **Run everything in a single process via `import uvicorn; uvicorn.run(...)` — never launch the server with `subprocess`, `os.system`, or a shell script, and never start Gradio's own dev server (`.launch()`) alongside a separately-run FastAPI process.** Mount Gradio onto the FastAPI app with `gradio.mount_gradio_app(app, ui, path="/")` and start the whole thing from `app.py`'s `if __name__ == "__main__":` block by calling `uvicorn.run(app, host="0.0.0.0", port=7860)` directly. One process, one port, no subprocess management — this is both the simplest thing that works (KISS) and what Hugging Face Spaces' single-port container model expects.

## Verified data sources for Phase 1

Use these three. They are free, require no API key, and are confirmed working as of mid-2026.

### A. World Bank Indicators API v2
- Base pattern: `https://api.worldbank.org/v2/country/{iso3}/indicator/{code}?format=json&per_page=20000`
- No auth. Supports `mrv=N` (most recent N values) and `date=2000:2026` ranges.
- Use for macro/economic/social/environment indicators that have a WDI code. Example codes to use directly (verify each still resolves before wiring it up, by calling the endpoint once and checking you get numeric data back for `IND`):
  - `NY.GDP.MKTP.CD` (GDP current US$), `NY.GDP.MKTP.KD.ZG` (GDP growth %), `NY.GDP.PCAP.CD` (GDP per capita), `FP.CPI.TOTL.ZG` (inflation), `SL.UEM.TOTL.ZS` (unemployment), `GC.DOD.TOTL.GD.ZS` (public debt to GDP), `BX.KLT.DINV.WD.GD.ZS` (FDI), `SP.POP.GROW` (population growth), `SP.URB.TOTL.IN.ZS` (urbanization), `SE.ADT.LITR.ZS` (literacy), `SP.DYN.LE00.IN` (life expectancy), `SH.DYN.MORT` (under-5 mortality), `SH.STA.MMRT` (maternal mortality), `SH.MED.PHYS.ZS` (physicians per 1,000), `SH.MED.BEDS.ZS` (hospital beds per 1,000), `EN.ATM.CO2E.PC` (CO2 per capita), `AG.LND.FRST.ZS` (forest cover %), `EG.FEC.RNEW.ZS` (renewable energy share), `GB.XPD.RSDV.GD.ZS` (R&D expenditure), `IP.PAT.RESD` (patents by residents), `IT.NET.USER.ZS` (internet penetration).
  - Full catalog of ~16,000 indicators is browsable at `https://api.worldbank.org/v2/indicator?format=json&per_page=20000` — search it programmatically for anything else needed (e.g. "Ease of Doing Business", "Logistics Performance Index" both exist as WDI codes; look them up rather than guessing).

### B. WHO Global Health Observatory (GHO) OData API
- Base pattern: `https://ghoapi.azureedge.net/api/{IndicatorCode}` (append `?$filter=SpatialDim eq 'IND'` to scope to a country)
- No auth. Full indicator catalog: `https://ghoapi.azureedge.net/api/Indicator`.
- Use for healthcare indicators not well covered by World Bank: vaccination coverage series, UHC service coverage index (`UHC_INDEX_REPORTED`), life expectancy detail (`WHOSIS_000001`), etc. Look up exact codes from the Indicator catalog endpoint rather than assuming them.
- Note: WHO has signaled this OData interface may be superseded by a newer implementation — if a call fails, check `https://www.who.int/data/gho/info/gho-odata-api` for the current base URL before assuming the whole source is dead.

### C. Our World in Data (OWID) Grapher CSV API — your highest-coverage source
- Pattern: `https://ourworldindata.org/grapher/{chart-slug}.csv` returns a clean CSV with columns `Entity, Code, Year, <value column>`.
- Pattern: `https://ourworldindata.org/grapher/{chart-slug}.metadata.json` returns citation info (`citationLong`, `citationShort`, source org, last updated, next update) — **use this to populate `source_name`/`source_url` automatically**, it's built for exactly that purpose.
- No auth, no rate limit issues for reasonable use. This single source covers most of the "index" style indicators the challenge asks for that don't have a clean government API, because OWID republishes them with citation metadata already attached: Human Development Index, World Happiness Report score, Corruption Perceptions Index, Press Freedom Index, Democracy Index (V-Dem and EIU variants), Global Gender Gap Index, Gini coefficient, CO2 emissions, Environmental Performance Index, Global Peace Index, and more.
- You do not know exact slugs in advance — find them by searching `https://ourworldindata.org/search?q=<term>` at build time, or by using known slugs such as `human-development-index`, `happiness-cantril-ladder`, `corruption-perception-index`, `democracy-index-eiu`, `gender-gap-index-wef`, `co2-emissions-per-capita`. **Verify each slug resolves (returns real CSV rows for IND) before committing it to the ingestion config — do not ship an unverified slug.**

### Deprioritized / defer to Phase 2
IMF's API uses a complex SDMX format with dataset-specific dataflow/codelist discovery — not worth the time pressure for Phase 1. Skip it; World Bank + OWID already cover GDP/inflation/debt adequately. Anything needing PDF-report extraction (e.g. QS/THE rankings detail, PISA subscores, some governance sub-indices) also goes to `data/deferred_indicators.md` for the Prompt-2 agent layer to fetch via restricted web search, not this phase.

## Architecture to build

```
my-bharat/
  app.py                      # FastAPI app; mounts Gradio UI at "/"; single uvicorn.run() entrypoint
  requirements.txt
  Dockerfile
  README.md                   # HF Spaces requires a specific YAML front-matter, see below
  common/
    __init__.py
    hocon_config.py              # one shared loader for sources.hocon / indicators.hocon
    countries.py                  # shared ISO3 country list/lookup used by ingestion, api, and ui
    formatting.py                 # shared number/date formatting helpers
  config/
    sources.hocon               # declarative registry of every data source (base URL, type, auth, docs)
    indicators.hocon           # declarative indicator registry, see schema below
  ingestion/
    __init__.py
    worldbank.py                # fetch_worldbank(indicator_code, iso3) -> list[Observation]
    who_gho.py                  # fetch_who(indicator_code, iso3) -> list[Observation]
    owid.py                      # fetch_owid(slug, iso3=None) -> list[Observation] (+ metadata fetch)
    pipeline.py                  # orchestrates all sources -> writes to db
  data/
    db.py                        # SQLite schema + read/write helpers (use sqlite3 or sqlmodel)
    snapshot/                    # committed .sqlite file, regenerated by scripts/refresh_data.py
    deferred_indicators.md
  api/
    __init__.py
    routes.py                    # FastAPI routers — the ONLY layer allowed to import data/db.py
    schemas.py                   # Pydantic response models
  ui/
    api_client.py                 # httpx wrapper around API_BASE_URL — the ONLY way ui/ reaches data
    theme.py                     # custom Gradio Theme
    dashboard.py                 # India global dashboard tab
    compare.py                   # country comparison tab
    worldmap.py                  # interactive choropleth tab (plotly)
    explorer.py                  # category/search/filter tab
  scripts/
    refresh_data.py              # CLI: python -m scripts.refresh_data
  tests/
    test_ingestion.py            # smoke test each source returns >0 rows for IND
    test_api.py
```

**Layering, restated concretely**: `ingestion/*.py` may import from `common/` and `data/db.py` only. `data/db.py` may import from `common/` only. `api/routes.py` may import from `common/`, `data/db.py`, and `ingestion/pipeline.py` (for the `/api/refresh` endpoint) only. Everything in `ui/` may import from `common/` and `ui/api_client.py` only — no `ui/*.py` file should ever contain `from data...` or `from ingestion...`. If you catch yourself about to write that import to save time, write the two-line `api_client.py` function instead; it's the whole point of the layering.

### `config/sources.hocon` — the single source of truth for where data comes from

Every place in the codebase that talks to an external source (ingestion modules now, the restricted web-search tool in Prompt 2 later) must read its base URL, auth requirement, and docs link from this file — never hardcode a base URL inline in a `.py` file. This is what makes "which sources are we trusting and where do they live" a one-file, auditable answer instead of something scattered across the codebase, and it's also what the judging criterion "source attribution for every dataset" is really asking you to be able to prove.

```hocon
sources {
  worldbank {
    type = "rest_json"
    base_url = "https://api.worldbank.org/v2"
    docs_url = "https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api-documentation"
    auth = "none"
    call_pattern = "{base_url}/country/{iso3}/indicator/{code}?format=json&per_page=20000"
    display_name = "World Bank Indicators API (WDI)"
  }
  who_gho {
    type = "odata"
    base_url = "https://ghoapi.azureedge.net/api"
    docs_url = "https://www.who.int/data/gho/info/gho-odata-api"
    auth = "none"
    call_pattern = "{base_url}/{code}?$filter=SpatialDim eq '{iso3}'"
    display_name = "WHO Global Health Observatory"
  }
  owid {
    type = "csv"
    base_url = "https://ourworldindata.org/grapher"
    docs_url = "https://docs.owid.io/projects/etl/api/chart-api/"
    auth = "none"
    call_pattern = "{base_url}/{slug}.csv"
    metadata_pattern = "{base_url}/{slug}.metadata.json"
    display_name = "Our World in Data"
  }
}

# Domains a restricted web-search tool is allowed to return results from.
# This list is the Prompt-2 chatbot's allowlist too — defined once, here, so
# "which sources do we trust" has exactly one answer across the whole app.
trusted_web_domains = [
  "worldbank.org", "imf.org", "un.org", "undp.org", "who.int", "unesco.org",
  "oecd.org", "weforum.org", "transparency.org", "rsf.org", "oxfordinsights.com",
  "worldjusticeproject.org", "itu.int", "wipo.int", "startupblink.com",
  "epi.yale.edu", "germanwatch.org", "iqair.com", "numbeo.com",
  "ourworldindata.org"
]
```

Load this once in `ingestion/pipeline.py` (e.g. `from pyhocon import ConfigFactory; SOURCES = ConfigFactory.parse_file("config/sources.hocon")`) and pass the resolved `base_url`/`call_pattern` into each fetcher — `worldbank.py`, `who_gho.py`, and `owid.py` should each take their connection details as arguments, not import a hardcoded URL string themselves. This also means adding a fourth source later (e.g. wiring up IMF properly, or a new OWID-style feed) is a config change plus one new fetcher function, not a hunt through existing files.

### `config/indicators.hocon` schema

Use HOCON (via `pyhocon` or `hocon-parser`) so every indicator is declared once, in one place, and both ingestion and UI read from it. The `source` field here must match a key defined in `sources.hocon` above — validate this at startup and fail loudly if an indicator references a source that doesn't exist. Example:

```hocon
indicators {
  gdp_growth {
    label = "GDP growth rate"
    category = "economy"
    unit = "%"
    source = "worldbank"          # must exist as sources.worldbank in sources.hocon
    source_code = "NY.GDP.MKTP.KD.ZG"
    higher_is_better = true
  }
  human_development_index {
    label = "Human Development Index"
    category = "society"
    unit = "index (0-1)"
    source = "owid"               # must exist as sources.owid in sources.hocon
    source_slug = "human-development-index"
    higher_is_better = true
  }
  life_expectancy {
    label = "Life expectancy at birth"
    category = "healthcare"
    unit = "years"
    source = "who_gho"            # must exist as sources.who_gho in sources.hocon
    source_code = "WHOSIS_000001"
    higher_is_better = true
  }
}
countries {
  default_focus = "IND"
  comparison_defaults = ["IND", "CHN", "USA", "BRA", "GBR"]
}
```

Aim for **35-45 indicators in this first wave**, roughly 4-6 per category (Economy, Society, Governance, Technology, Education, Healthcare, Environment, Safety, Equality, Digital Government), chosen because they map cleanly to one of the three verified sources above. Put everything else in `deferred_indicators.md` with a one-line note on why (no clean API / needs PDF extraction / needs agent).

### Data model (SQLite)

```sql
CREATE TABLE observations (
  indicator_id TEXT NOT NULL,
  country_iso3 TEXT NOT NULL,
  year INTEGER NOT NULL,
  value REAL,
  source_name TEXT NOT NULL,
  source_url TEXT NOT NULL,
  source_last_updated TEXT,
  retrieved_at TEXT NOT NULL,
  PRIMARY KEY (indicator_id, country_iso3, year)
);
CREATE INDEX idx_obs_indicator ON observations(indicator_id);
CREATE INDEX idx_obs_country ON observations(country_iso3);
```

### FastAPI endpoints (`api/routes.py`)

- `GET /api/indicators` — list all indicators from the HOCON registry with metadata (category, unit, label).
- `GET /api/country/{iso3}` — latest value for every indicator for one country, each with source + retrieved_at.
- `GET /api/history/{indicator_id}/{iso3}` — full time series for one indicator/country.
- `GET /api/compare?indicator={id}&countries=IND,CHN,USA` — latest values across countries for one indicator, for the comparison view and choropleth.
- `GET /api/category/{category}` — all indicators in a category with latest India values.
- `GET /api/sources` — distinct list of every source used, with URLs, for a "Data Sources" page (required feature: source attribution for every dataset).
- `POST /api/refresh` — re-runs `ingestion/pipeline.py` synchronously and returns a summary (rows updated per source). Protect with a simple header token read from an env var so random visitors can't hammer it.
- All responses are Pydantic models in `api/schemas.py`; every observation-bearing response includes `source_name`, `source_url`, `retrieved_at`.

## Gradio UI — make this genuinely visually appealing, not a default gr.Interface

Use `gr.Blocks` with a custom `gr.Theme` (India-tricolor accent used sparingly and tastefully — not literal orange/white/green blocks everywhere, think one accent color for primary actions plus a clean neutral palette). Mount it into the FastAPI app with `gradio.mount_gradio_app(app, ui, path="/")` so one process serves both API and UI on one port — required for a single-container HF Space.

Required tabs (mapping directly to the challenge's "Core Features"):

1. **Global dashboard for India** — KPI cards (rank/value + trend arrow) grouped by category, using `gr.HTML`/custom cards, not plain `gr.Textbox`. Each card links to its source.
2. **Country comparison dashboard** — multi-select country picker + indicator picker → grouped bar chart or radar chart (Plotly via `gr.Plot`).
3. **Interactive world map** — Plotly choropleth (`px.choropleth`) for the selected indicator, India highlighted with a distinct border.
4. **Historical trend analysis** — line chart over time per indicator/country (Plotly), with a year-range slider.
5. **Category-wise ranking explorer** — searchable/filterable `gr.Dataframe` of all countries for a chosen indicator, sortable, with India's row pinned/highlighted.
6. **Search and filter across all indicators** — a text box that filters the indicator list by label/category (client-side filter over `/api/indicators`, no LLM needed here — that's Phase 2's job).
7. **Source attribution** — every chart, KPI card, and table row must expose its source directly on hover or via a small expandable disclosure right next to that piece of data — not only as a page-level footer. A user looking at one number should be able to see where *that specific number* came from without leaving the view. Implementation pattern:
   - **KPI/indicator cards**: render each card with a small "ⓘ" affordance (`gr.HTML` component) that either shows a native tooltip via the `title` attribute (hover, zero extra JS) or toggles a tiny inline panel on click showing `source_name`, `source_url` (as a link), and `retrieved_at`. Use one pattern consistently across the app, not a mix.
   - **Plotly charts** (world map, trend lines, comparison bars): put the source in the `hovertemplate` so it appears in the same tooltip as the data point itself (e.g. `"%{y}<br>Source: World Bank (WDI)<extra></extra>"`), and additionally add a small `gr.Accordion("Source & methodology", open=False)` under each chart with the full citation, source URL, and retrieved date for anyone who wants more than the hover gives them.
   - **Dataframe/ranking explorer**: add a `source` column (rendered as a short label, e.g. "OWID") that's clickable/expandable to the full URL, rather than requiring a separate lookup.
   - Every one of these must pull from the same `source_name`/`source_url`/`retrieved_at` fields already returned by the FastAPI layer — do not maintain source text separately in the UI layer, or the two will drift out of sync.
   - Keep a dedicated "Data Sources" tab too (listing everything from `/api/sources`) as the comprehensive reference, but it supplements the inline hover/expand affordances above — it doesn't replace them. A grader should never have to leave the chart they're looking at to find out where its number came from.
8. Responsive layout: use `gr.Row`/`gr.Column` with sensible `scale=` values; test at narrow widths.

Visual polish checklist: consistent spacing, a real color system (not default Gradio orange), readable typography, loading states while `/api/refresh` runs, empty/error states that explain what's missing rather than crashing.

## Dockerfile and Hugging Face Spaces deployment

Create the Space named **`my-bharat`**, SDK = Docker (not the Gradio SDK directly — Docker gives you full control to run FastAPI + Gradio together on one port, which HF Spaces requires to be `7860`).

`README.md` must start with this exact YAML front-matter for HF Spaces to recognize it:

```yaml
---
title: My Bharat
emoji: 🌍
colorFrom: orange
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---
```

`Dockerfile`:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 7860
ENV PYTHONUNBUFFERED=1
CMD ["python", "app.py"]
```

`app.py` end-of-file pattern:

```python
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=7860)
```

Programmatic creation and push (use `huggingface_hub`, which the coding agent should install and use rather than expecting the human to click through the website):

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

This requires an HF token with write access set as `HF_TOKEN` in the environment before running. If no token is available in this environment, generate the Space files and give the human the exact `huggingface-cli login` + `huggingface-cli upload` (or `git push`) commands to run themselves — do not silently skip deployment.

## Build order (do these in sequence, verify each before moving on)

1. Scaffold the repo structure above.
2. Write `config/sources.hocon` (the three verified sources + `trusted_web_domains`), then `config/indicators.hocon` with the ~35-45 verified indicators, each `source` field validated against a key in `sources.hocon`.
3. Implement `ingestion/worldbank.py`, `who_gho.py`, `owid.py` — each reading its connection details from `sources.hocon` (not hardcoded), with a `if __name__ == "__main__"` smoke test that fetches one indicator for `IND` and prints the result.
4. Implement `data/db.py` and `ingestion/pipeline.py`; run `scripts/refresh_data.py` and confirm `data/snapshot/*.sqlite` is populated with real numbers and real source URLs (spot-check 5 values against the source website manually).
5. Implement the FastAPI routes; hit each endpoint with `curl`/`httpie` and confirm shapes match the Pydantic schemas.
6. Build the Gradio UI tab by tab, wiring each tab exclusively through `ui/api_client.py` to the FastAPI routes — never a direct import of `data/db.py` (see the layering rule; this is what keeps a future split into separately hosted UI and API services a config change, not a rewrite).
7. Write the Dockerfile + README front-matter; build the image locally (`docker build . && docker run -p 7860:7860 ...`) and confirm it serves before touching Hugging Face.
8. Create the `my-bharat` Space and push.
9. Commit the final working state to git with a clear message (e.g. "Phase 1 complete: ingestion, API, UI, deployed"). This is the handoff point for the Prompt-2 session.
10. Report back: which indicators are live, which were deferred, and the live Space URL.
