# Prompt 2 — Add the AI agent, chatbot, and natural-language layer to "My Bharat"

## How to run this prompt
Use this in **GitHub Copilot Chat, Agent Mode, with Claude Sonnet 4.6 selected**, inside VS Code with the same `my-bharat` project folder open that Prompt 1 finished (not a fresh empty folder — it needs to see the existing `config/`, `data/`, `api/`, `ui/` code to extend it correctly). Start this as a **new agent session** from Prompt 1's, but tell it to look before it leaps: your first instruction alongside pasting this file should be "read `config/sources.hocon`, `config/indicators.hocon`, `data/db.py`, and `api/routes.py` before writing anything, so you're extending the real schema, not guessing it."

Same operating notes as Prompt 1 apply here:
- Let it run and read output from real terminal commands (installing `agent-framework`, running smoke-test chat queries) rather than only writing code it hasn't executed.
- Approve tool-use confirmation prompts for commands that match this file (`pip install`, running the chatbot smoke test, `huggingface_hub` upload) — nothing else.
- Commit after each major addition (tools module, chat agent, new Gradio tab, deployment push) so you have rollback points if the guardrail logic needs a redo.
- If it starts proposing changes to Phase 1's data model, ingestion modules, or Dockerfile, stop it — this prompt is additive only; anything that looks like a rewrite of already-working Phase 1 code is a sign it's lost context, and you should point it back at the specific files above.

---

This builds directly on top of Prompt 1's finished FastAPI + Gradio app, which is already deployed to the Hugging Face Space **`my-bharat`** with a populated, source-cited SQLite snapshot of real indicator data. Do not re-architect Phase 1. Your job is additive: give the existing data a language interface, and only reach outside that data (via a restricted web search tool) for the handful of indicators Phase 1 deliberately deferred.

## The one rule that matters most

**The agent must never state a number that isn't backed by either (a) a row in the Phase-1 database, or (b) a fresh tool call it just made and cached.** Data Coverage & Accuracy is 20% of the judging score — the single biggest category after UX/design. An LLM confidently reciting a plausible-sounding rank from memory is the single easiest way to lose those points. Every numeric claim in a chatbot answer or generated summary must be traceable to a tool result, and the UI must show that source next to the claim, exactly like the Phase-1 dashboard does.

Concretely: give the agent **tools that return structured data**, not a blank text box to free-associate in. Treat this like RAG, but the "retrieval" is a deterministic SQL/API lookup against your own trusted database first, and a domain-restricted web search only as a fallback for the specific indicators you marked deferred in `data/deferred_indicators.md`.

## Framework: Microsoft Agent Framework (Python)

Install `agent-framework` (successor to Semantic Kernel + AutoGen — same team, unifies simple agent abstractions with enterprise-grade session/middleware/telemetry, plus graph-based multi-agent workflows). Use it for:

- Model-agnostic chat client wiring (works with OpenAI-compatible endpoints; if you're using Anthropic's API instead, use Agent Framework's model-client abstraction with an OpenAI-compatible-shim or its Anthropic integration if available — check current docs, this ecosystem moves fast).
- Function/tool calling for your grounded data lookups.
- A lightweight workflow: `nl_query_agent` → `insight_agent` → `chatbot_agent`, or just one well-tooled agent if the challenge timeline doesn't justify multi-agent orchestration. Don't over-engineer this under time pressure — one agent with 4-5 well-defined tools will satisfy the "AI Integration" judging criterion just as well as a multi-agent graph, and will be far faster to get working.

Before wiring anything, check the current Agent Framework docs at `https://learn.microsoft.com/en-us/agent-framework/` for the exact tool-definition and model-client syntax — API surfaces on new frameworks shift quickly, don't rely on possibly-stale examples.

**Important caveat on web search**: Agent Framework's built-in hosted web-search tool is provider-side (e.g. bundled with certain OpenAI/Azure clients) and there's no confirmed way to restrict it to a domain allowlist out of the box. Do not rely on it for the "restrict to trusted sources" requirement. Instead, build your own tool function (see below) that wraps a search API you control the filtering on, and register that as a custom Agent Framework tool.

## Tools to give the agent

Same layering rule as Phase 1 applies here: these tool functions must call `data/db.py` directly (they live in `agent/`, which — like `api/` — is allowed to sit next to the data layer), but they must **not** be imported into `ui/`. The Gradio chatbot tab talks to the agent through a small `ui/agent_client.py` (same pattern as `ui/api_client.py`), so `ui/` still only ever knows about HTTP-shaped calls and stays free to be hosted separately from everything else later. If it's simpler given the timeline, exposing the agent itself as one more FastAPI route (e.g. `POST /api/chat`) that `ui/agent_client.py` calls is the more consistent choice — prefer that over a second, parallel way for `ui/` to reach the backend.

Define these as plain Python functions with type hints and docstrings (Agent Framework will introspect them for tool schemas):

```python
def get_indicator_value(indicator_id: str, country_iso3: str, year: int | None = None) -> dict:
    """Look up a single indicator value from the verified database.
    Returns {value, unit, year, source_name, source_url, retrieved_at} or
    {found: False} if not present — the agent MUST say it doesn't know
    rather than guess when this returns found: False."""

def get_indicator_history(indicator_id: str, country_iso3: str) -> list[dict]:
    """Full time series for one indicator/country, for trend/prediction questions."""

def compare_countries(indicator_id: str, countries: list[str]) -> list[dict]:
    """Latest values for one indicator across multiple countries, for comparison questions."""

def search_indicators(query: str) -> list[dict]:
    """Fuzzy-match a natural language phrase (e.g. 'innovation ranking') against the
    indicators.hocon registry's labels/categories/aliases. This is what powers
    'Show India's innovation ranking' style natural-language search — resolve the
    phrase to an indicator_id via this tool, THEN call get_indicator_value. Do not
    let the model just answer from its own knowledge of what indices exist."""

def restricted_web_search(query: str, indicator_hint: str) -> dict:
    """ONLY for indicators listed in data/deferred_indicators.md. Searches a fixed
    allowlist of trusted domains and returns {value, snippet, source_url, fetched_at}
    or {found: False}. Every successful result is written back into the observations
    table with source_name='web:<domain>' so it becomes a normal, cited row and the
    next query is answered deterministically from the database instead of re-searching."""
```

### Implementing `restricted_web_search`

Do not use a general open web search, and do not hardcode a domain list in this module. Phase 1 already defined `trusted_web_domains` in `config/sources.hocon` as the single source of truth for every trusted domain in the app — load it from there:

```python
from pyhocon import ConfigFactory

SOURCES = ConfigFactory.parse_file("config/sources.hocon")
ALLOWED_DOMAINS = SOURCES.get("trusted_web_domains")
```

This means adding or removing a trusted domain is a one-line change in `sources.hocon`, and both the Phase-1 ingestion allowlist reasoning and the Phase-2 search tool stay guaranteed to agree — there's no way for the chatbot to trust a domain the rest of the app doesn't.

Use a search API that supports domain filtering — e.g. a Bing Web Search resource with a `site:` filter added to the query, or a search provider (Tavily, Serper, etc.) that accepts an `include_domains` parameter — and pass `ALLOWED_DOMAINS` straight in. If the chosen search provider doesn't support native domain filtering, fall back to appending `OR site:domain1 OR site:domain2 ...` (built from `ALLOWED_DOMAINS`) to the query, and post-filter results by checking the returned URL's hostname against `ALLOWED_DOMAINS` before returning anything to the agent — never pass through a result from an unlisted domain, even if the search API returned it.

If a feature needs domains beyond the Phase-1 list (e.g. news integration for "explain the ranking change"), add a second named list in `sources.hocon` — e.g. `trusted_news_domains` — rather than widening `trusted_web_domains` itself, so the core data-fetching allowlist stays exactly as tight as the challenge brief's Data Sources section.

Cache every successful lookup (value + source + timestamp) back into the same SQLite table Phase 1 uses, so cost and latency drop to near-zero after the first query for any given indicator, and so the number becomes citable the normal way everywhere else in the UI.

## Features to build (mapped to the challenge's bonus list)

1. **AI chatbot** — new Gradio `gr.Chatbot` tab. System prompt instructs the agent: always call a tool before stating a number; always show `source_name`/`source_url` inline in the answer (e.g. "India ranks 134th on the Human Development Index (0.644, 2023) — source: UNDP via Our World in Data, retrieved 2026-07-25."); if `found: False` from every tool, say so plainly instead of estimating.
2. **Natural language search** — a search box wired to `search_indicators` → `get_indicator_value`, rendering the matched chart, not a text answer. This reuses Phase 1's chart components; the agent's job is just query→indicator_id resolution.
3. **AI-generated annual report card** — a button that calls `get_indicator_history` for every indicator in a category, feeds the *structured* results (not free text) into a summarization prompt, and renders a short narrative plus the underlying numbers side by side so a reader can verify every sentence against a number on screen.
4. **Ranking predictions** — simple, defensible approach: linear/trend extrapolation computed in Python from `get_indicator_history` (e.g. numpy polyfit), with the LLM used only to phrase the caveat-laden narrative around a number you computed deterministically — do not ask the LLM to invent a future rank itself.
5. **News integration explaining ranking changes** — use `restricted_web_search` scoped additionally to reputable news domains you choose to add to the allowlist for this feature only, and always show the article source + date next to any explanation.
6. **Data quality / confidence indicators** — surface `retrieved_at` age and whether a value came from the verified DB vs. `restricted_web_search` directly in the UI (e.g. a small "verified source" vs "web-sourced" badge) — this doubles as an honest answer to the judging criterion, not just a UX nicety.

## Guardrails to implement, not just describe

- A response post-processor that scans the agent's final answer for number-like tokens and rejects/retries the turn if a number appears that wasn't present in any tool result returned during that turn. Simple regex + tool-result diffing is enough; don't over-build this.
- Rate/size limits on `restricted_web_search` (e.g. max 5 calls per chat turn) so a single confused query can't spiral into excessive fetching.
- Every chatbot and NL-search response must render its sources using the same inline hover/expandable affordance from Phase 1 (the "ⓘ" tooltip/accordion pattern), not just mention the source in prose — a chat answer with a number should carry the same clickable, always-visible-on-hover source badge as the dashboard cards it's citing, since the underlying data is the same table.

## Deployment: update the existing `my-bharat` Space

No new Space, no Dockerfile rewrite — you're extending the same container.

1. Add `agent-framework` and your chosen search-provider SDK to `requirements.txt`.
2. Add the new tool modules under `agent/` (e.g. `agent/tools.py`, `agent/chat_agent.py`) and a new Gradio tab in `ui/chatbot.py`, wired into the same `gr.Blocks` app from Phase 1.
3. Add required secrets in the HF Space's **Settings → Variables and secrets** (not committed to the repo): your model API key (`ANTHROPIC_API_KEY` or `OPENAI_API_KEY`), and your search provider key (e.g. `BING_SEARCH_KEY` or `TAVILY_API_KEY`). Read them via `os.environ` — never hard-code.
4. Push the update the same way as Phase 1:

```python
from huggingface_hub import HfApi
HfApi().upload_folder(
    folder_path=".",
    repo_id="my-bharat",
    repo_type="space",
    ignore_patterns=[".git*", "__pycache__/*", "*.pyc", "tests/*"],
)
```

5. Watch the Space's build logs after push (via the HF web UI or `huggingface_hub.HfApi().list_space_runtime_status`/logs) to confirm the container rebuilds cleanly with the new dependencies before considering this done.
6. Smoke-test in the live Space: ask the chatbot "What is India's rank on the Human Development Index?" and confirm the answer includes a real number with a visible, correct source — this is your end-to-end proof the grounding rule above is actually enforced, not just documented.
