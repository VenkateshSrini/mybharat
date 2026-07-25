# Prompt 2 — Add the AI agent, chatbot, and natural-language layer to "My Bharat"

## How to run this prompt
Use this in **GitHub Copilot Chat, Agent Mode, with Claude Sonnet 4.6 selected**, inside VS Code with the same `my-bharat` project folder open that Prompt 1 finished (not a fresh empty folder — it needs to see the existing `config/`, `data/`, `api/`, `ui/` code to extend it correctly). Start this as a **new agent session** from Prompt 1's, but tell it to look before it leaps: your first instruction alongside pasting this file should be "read `config/sources.hocon`, `config/indicators.hocon`, `data/db.py`, and `api/routes.py` before writing anything, so you're extending the real schema, not guessing it."

Same operating notes as Prompt 1 apply here:
- Let it run and read output from real terminal commands (installing `agent-framework`, running smoke-test chat queries) rather than only writing code it hasn't executed.
- Approve tool-use confirmation prompts for commands that match this file (`pip install`, running the chatbot smoke test, `docker build`) — nothing else.
- Commit after each major addition (tools module, chat agent, new Gradio tab, deployment push) so you have rollback points if the guardrail logic needs a redo.
- If it starts proposing changes to Phase 1's data model, ingestion modules, or Dockerfile, stop it — this prompt is additive only; anything that looks like a rewrite of already-working Phase 1 code is a sign it's lost context, and you should point it back at the specific files above.

---

This builds directly on top of Prompt 1's finished FastAPI + Gradio app, already packaged as the `my-bharat` Docker image with a populated, source-cited SQLite snapshot of real indicator data. Do not re-architect Phase 1. Your job is additive: give the existing data a language interface, and only reach outside that data (via a restricted web search tool) for the handful of indicators Phase 1 deliberately deferred.

## The one rule that matters most

**The agent must never state a number that isn't backed by either (a) a row in the Phase-1 database, or (b) a fresh tool call it just made and cached.** Data Coverage & Accuracy is 20% of the judging score — the single biggest category after UX/design. An LLM confidently reciting a plausible-sounding rank from memory is the single easiest way to lose those points. Every numeric claim in a chatbot answer or generated summary must be traceable to a tool result, and the UI must show that source next to the claim, exactly like the Phase-1 dashboard does.

Concretely: give the agent **tools that return structured data**, not a blank text box to free-associate in. Treat this like RAG, but the "retrieval" is a deterministic SQL/API lookup against your own trusted database first, and a domain-restricted web search only as a fallback for the specific indicators you marked deferred in `data/deferred_indicators.md`.

## KISS and DRY apply here too

Same layering discipline as Phase 1 — see Prompt 1's ground rule 5 — extends to this layer without exception:
- One provider factory, one place (`common/llm_factory.py`, detailed below) — never construct a chat client inline in more than one file.
- One tool module (`agent/tools.py`) is the single place that calls `data/db.py` for agent purposes — don't duplicate query logic that already exists in `api/routes.py`; if a tool needs exactly what an API route already computes, have the tool call the route's underlying function (refactor that function into `common/` or `data/db.py` if it's currently only reachable through the FastAPI route object) rather than re-writing the SQL.
- One guardrail, implemented once as agent middleware (below), not scattered ad-hoc checks across every feature that calls the agent.
- Don't build a multi-agent graph, a custom orchestration loop, or a vector database for this. The framework's own `ChatAgent` tool-calling loop (the "harness" — see below) already does the orchestration; adding a second layer on top of it is complexity this project doesn't need.

## Framework: Microsoft Agent Framework (Python) — use its agent harness, don't reimplement it

Microsoft Agent Framework (MAF) reached general availability in 2026 as the unified successor to Semantic Kernel and AutoGen. Install the core package:

```
pip install agent-framework
```

**Use the framework's own agent harness — the `ChatAgent` class — rather than hand-rolling a chat-completion loop.** `ChatAgent` already does the tool-calling loop (send message → model requests a tool → framework executes it → result goes back to the model → repeat until the model produces a final answer), conversation state via `AgentThread`, and a middleware pipeline for intercepting requests/responses. This is what "agent harness" means in this prompt: you configure `ChatAgent` with a chat client, tools, and middleware, and let it run the loop — you do not write your own `while` loop calling the LLM API directly.

Confirmed core building blocks (verified against current Microsoft Learn docs — re-check `https://learn.microsoft.com/en-us/agent-framework/` if anything below doesn't match what's installed, since this is a fast-moving 1.0 product): `ChatAgent(chat_client=..., name=..., instructions=..., tools=[...], middleware=[...])` to construct the agent, `agent.get_new_thread()` for a per-session `AgentThread`, and `await agent.run(user_message, thread=thread)` to invoke it. The exact, canonical construction call for this project is in the "One harness class for every provider" section immediately below — this section just establishes the concepts before the concrete code.

- Tool functions are passed as plain Python functions with type hints and docstrings, as already shown in the "Tools to give the agent" section — the framework introspects the signature and docstring to build the tool schema automatically. **Before relying on this, verify the exact decorator/registration mechanism against the installed version** by running `python -c "import agent_framework; help(agent_framework.ChatAgent.__init__)"` in the terminal — some MAF releases require an explicit `@ai_function`-style decorator on tool functions and some accept bare functions in the `tools=[...]` list; don't assume, check what's actually installed before writing all five tools.
- `agent.get_new_thread()` gives you an `AgentThread` for conversation memory within one chat session — pass the same `thread` object on every `agent.run(...)` call for a given Gradio chat session so the model has the conversation history. Do not create a new thread per message.
- Middleware comes in two flavors and both are used below: `@chat_middleware` intercepts right before/after the raw LLM call (use this to trim conversation history for token efficiency), and `@agent_middleware` wraps the whole agent run including tool calls (use this for the grounding guardrail, since it needs to see which tools were actually called).

### One harness class for every provider — `ChatAgent`, never a provider-specific shortcut

This is a hard rule, not a preference: **every provider is used through the exact same `ChatAgent(chat_client=..., ...)` call, with only the `chat_client` object swapped.** Both `OpenAIChatClient` and `AnthropicClient` implement the same `ChatClientProtocol` that `ChatAgent` expects — that's confirmed directly in the current `ChatAgent` docs signature (`__init__(chat_client: ChatClientProtocol, ...)`) and in the `AnthropicClient` docs page, which documents it as an "Anthropic Chat client" constructed the same way (`model_id=`, `api_key=`) as `OpenAIChatClient`. Because of that, `common/llm_factory.py`'s only job is to **return a bare client object** — it must never itself construct or return a `ChatAgent`, and the rest of the codebase must never call it.

Some provider clients also expose their own convenience shortcut for going straight from client to agent — e.g. `AnthropicClient().as_agent(...)` or `OpenAIChatClient().create_agent(...)`. **Do not use these anywhere in this codebase.** They're convenience wrappers that may apply provider-specific defaults or a slightly different construction path than a direct `ChatAgent(chat_client=...)` call, which is exactly the inconsistency that would make middleware behave differently per provider. There must be exactly one place in the codebase that constructs a `ChatAgent` (`agent/chat_agent.py`, below), and it must always look identical regardless of which provider `LLM_PROVIDER` selects:

```python
# agent/chat_agent.py — the ONLY place ChatAgent is constructed, for every provider
from agent_framework import ChatAgent
from common.llm_factory import get_chat_client
from agent.tools import get_indicator_value, get_indicator_history, compare_countries, search_indicators, restricted_web_search
from agent.middleware import grounding_guardrail, trim_history_middleware

SYSTEM_PROMPT = "..."  # keep short — see Token Efficiency section

def build_agent() -> ChatAgent:
    return ChatAgent(
        chat_client=get_chat_client(),   # only this line changes behavior based on LLM_PROVIDER
        name="my_bharat_assistant",
        instructions=SYSTEM_PROMPT,
        tools=[get_indicator_value, get_indicator_history, compare_countries, search_indicators, restricted_web_search],
        middleware=[trim_history_middleware, grounding_guardrail],
    )
```

Because `middleware=[...]` is a `ChatAgent` constructor argument rather than something attached to the provider client, using this one construction path for all three providers is what guarantees the grounding guardrail and the history-trimming middleware run identically no matter which `LLM_PROVIDER` is selected — that's the whole point of standardizing on this pattern.

## Provider configuration — OpenAI, Anthropic, and Gemini, selected and configured entirely from environment variables

### Environment variable precedence: Docker wins, `.env` is the fallback

This is implemented with one specific, well-defined mechanism — not a custom precedence check you write by hand. `python-dotenv`'s `load_dotenv()` function defaults to `override=False`, meaning **it only sets a variable if that variable is not already present in `os.environ`**. Since Docker's `-e` flags / `--env-file` / `docker-compose environment:` are injected into `os.environ` before your Python process even starts, calling `load_dotenv(override=False)` at the very top of `app.py` — before anything else reads `os.environ` — gives you exactly the behavior you asked for with zero custom logic:

```python
# app.py — the very first lines, before any other import that might read os.environ
from dotenv import load_dotenv
load_dotenv(override=False)   # fills in any variable NOT already set via docker run -e / --env-file;
                                # never overwrites a variable that's already present in the environment
```

Add `python-dotenv` to `requirements.txt`. Ship a `.env.example` (committed, no real keys) documenting every variable below; keep the real `.env` in `.gitignore` for local development only — it must never be committed to the repo or baked into the image. Real deployments pass secrets via `docker run -e KEY=value ...` or `--env-file some-real.env` (kept outside the repo) or whatever secret-injection mechanism the eventual host provides — which is exactly the case `override=False` is designed to defer to.

### Environment variables (exact names — use these, not variations)

| Variable | Required | Meaning |
|---|---|---|
| `LLM_PROVIDER` | yes | One of `openai`, `anthropic`, `gemini`. Selects which branch of `common/llm_factory.py` runs. |
| `LLM_MODEL` | no | Model id/name to use, for **any** of the three providers. Passed explicitly as `model_id=` to whichever client is constructed — see the note below on why this is deliberate. If unset, each provider branch falls back to a cost-efficient default (see Token Efficiency section). |
| `OPENAI_API_KEY` | only if `LLM_PROVIDER=openai` | Standard OpenAI API key. |
| `ANTHROPIC_API_KEY` | only if `LLM_PROVIDER=anthropic` | Standard Anthropic API key. |
| `GEMINI_API_KEY` | only if `LLM_PROVIDER=gemini` | Google AI Studio API key. |
| `SEARCH_PROVIDER_API_KEY` | only if the restricted web search tool is wired up | Key for whichever domain-filterable search API you chose (Bing Web Search, Tavily, etc). |

**Why `LLM_MODEL` is passed explicitly instead of relying on each provider's own native env var:** `AnthropicClient` can read a model name from an environment variable automatically when constructed with no arguments, but current Microsoft documentation is inconsistent about the exact variable name (`ANTHROPIC_CHAT_MODEL` on one page, `ANTHROPIC_CHAT_MODEL_ID` on another — likely a docs-versioning artifact of a fast-moving 1.0 product). Rather than guess which one the installed version actually reads, `common/llm_factory.py` below sidesteps the question entirely: every branch reads our own single `LLM_MODEL` variable and passes it explicitly as the `model_id=` constructor argument, which is a directly confirmed parameter name for both `OpenAIChatClient` and `AnthropicClient`. One variable name, one place it's read, no ambiguity.

### `common/llm_factory.py` — the one place a chat client is constructed (never a `ChatAgent`)

```python
import os
from dotenv import load_dotenv

load_dotenv(override=False)


def get_chat_client():
    """Returns a bare chat client — NOT a ChatAgent — selected and configured entirely
    from environment variables. Every provider returns an object satisfying the same
    ChatClientProtocol that agent_framework.ChatAgent(chat_client=...) expects, so the
    single agent/chat_agent.py construction path (see above) behaves identically
    regardless of which branch runs. Docker-injected env vars win over .env by
    construction (see load_dotenv(override=False) above)."""
    provider = os.environ.get("LLM_PROVIDER", "openai").lower()
    model = os.environ.get("LLM_MODEL")  # None is fine — each branch has its own default below

    if provider == "openai":
        from agent_framework.openai import OpenAIChatClient
        api_key = os.environ["OPENAI_API_KEY"]
        return OpenAIChatClient(model_id=model or "gpt-4o-mini", api_key=api_key)  # cost-efficient default

    if provider == "anthropic":
        from agent_framework.anthropic import AnthropicClient
        api_key = os.environ["ANTHROPIC_API_KEY"]
        # Constructed the same way as OpenAIChatClient — model_id= and api_key= are the
        # confirmed direct constructor parameters (see current agent_framework.anthropic.AnthropicClient
        # docs). Deliberately not relying on AnthropicClient()'s own environment auto-read,
        # for the reason explained above.
        return AnthropicClient(model_id=model or "claude-haiku-4-5", api_key=api_key)  # cost-efficient default

    if provider == "gemini":
        # MAF has no dedicated Gemini chat client as of this writing. Google publishes an
        # OpenAI-compatible endpoint for Gemini (confirmed at https://ai.google.dev/gemini-api/docs/openai),
        # so route Gemini through agent_framework's OpenAI client pointed at that endpoint —
        # it still satisfies the same ChatClientProtocol, so ChatAgent treats it identically.
        from agent_framework.openai import OpenAIChatClient
        from openai import AsyncOpenAI
        api_key = os.environ["GEMINI_API_KEY"]
        gemini_openai_compat_client = AsyncOpenAI(
            api_key=api_key,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        )
        # Verify the exact keyword OpenAIChatClient uses to accept a pre-built AsyncOpenAI
        # client (commonly `client=` in current MAF releases) by checking
        # `python -c "from agent_framework.openai import OpenAIChatClient; help(OpenAIChatClient.__init__)"`
        # before finalizing — do not guess the parameter name if it errors.
        return OpenAIChatClient(model_id=model or "gemini-2.5-flash", client=gemini_openai_compat_client)  # cost-efficient default

    raise ValueError(
        f"Unknown LLM_PROVIDER '{provider}'. Set LLM_PROVIDER to one of: openai, anthropic, gemini "
        f"(via Docker environment or .env)."
    )
```

Every other module that needs a chat client (the main chatbot agent, the insight-summary generator, the ranking-prediction narrator) imports `get_chat_client` from `common/llm_factory.py` and passes its return value straight into `ChatAgent(chat_client=...)` — this is the DRY rule from above applied concretely: **exactly one function in the whole codebase constructs a chat client, and exactly one function constructs a `ChatAgent` from it.**

**Important caveat on web search**: MAF's built-in hosted web-search tool (available on some providers) is provider-side and there's no confirmed way to restrict it to a domain allowlist out of the box. Do not rely on it for the "restrict to trusted sources" requirement. Instead, build your own tool function (see below) that wraps a search API you control the filtering on, and register that as a custom tool passed into `ChatAgent(tools=[...])`.

## Token efficiency — exact settings, not general advice

These are deliberately specific so there's nothing left to interpret:

1. **Response length cap.** Pass `max_tokens=600` for the chatbot's conversational answers and `max_tokens=250` for the natural-language-search indicator-resolution call (that call only ever needs to return an `indicator_id`, not prose). Set this via the chat client's per-call options (`ChatOptions(max_tokens=...)` passed to `agent.run(...)`, or the equivalent keyword the installed MAF version exposes — confirm the exact call shape with `help(agent.run)` once, since this is one of the few places worth a quick introspection check before writing all call sites).
2. **Bounded conversation history via `chat_middleware`.** Don't let a long chat session's token cost grow unbounded. Implement a `@chat_middleware` that trims `context.messages` to the system instructions plus the last 6 user/assistant turns before forwarding to the model:
   ```python
   from agent_framework import chat_middleware, ChatContext

   MAX_HISTORY_MESSAGES = 6

   @chat_middleware
   async def trim_history_middleware(context: ChatContext, next):
       system_msgs = [m for m in context.messages if m.role == "system"]
       other_msgs = [m for m in context.messages if m.role != "system"]
       context.messages = system_msgs + other_msgs[-MAX_HISTORY_MESSAGES:]
       await next(context)
   ```
   Register it on the agent: `ChatAgent(..., middleware=[trim_history_middleware, grounding_guardrail])`.
3. **Short, non-redundant tool docstrings.** Every tool's docstring is sent to the model as part of the tool schema on *every single call* — keep each one to 1-3 sentences (as already written in the tool definitions below) and never repeat the same explanation across two tools' docstrings.
4. **Narrow tool return payloads.** Tools return only the fields the model needs to answer and cite (`value`, `unit`, `year`, `source_name`, `source_url`, `retrieved_at`) — never dump a full database row or an entire indicator's full history when only the latest value was asked for. `get_indicator_history` is the one exception (it's explicitly for trend questions) — even there, cap it to the last 20 years unless a wider range is explicitly requested.
5. **Cost-efficient default models per provider**, used whenever `LLM_MODEL` is unset (already reflected in `common/llm_factory.py` above): `gpt-4o-mini` for OpenAI, `claude-haiku-4-5` for Anthropic, `gemini-2.5-flash` for Gemini. `LLM_MODEL` always overrides these if the person running the app wants a stronger model.
6. **One tool call per fact, not a chain of exploratory calls.** Tool docstrings explicitly state the resolution order (`search_indicators` → `get_indicator_value`) so the model doesn't need to guess-and-check across multiple tools for a single fact.
7. If the installed Anthropic provider exposes prompt-caching controls (check `agent_framework.anthropic` docs for a `cache_control`-style option), mark the tool-definitions/system-instructions block as cacheable — this is a real Anthropic API feature that reduces token cost on repeated calls within a short window, but only wire it up if you can confirm the exact parameter in the installed version; don't guess at cache-control syntax.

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

Implement the grounding check as `agent_middleware` — the mechanism built for exactly this, since it wraps the whole run including which tools fired:

```python
import re
from agent_framework import agent_middleware, AgentRunContext

NUMBER_PATTERN = re.compile(r"\d[\d,]*\.?\d*")

@agent_middleware
async def grounding_guardrail(context: AgentRunContext, next):
    await next(context)
    tool_call_results_text = " ".join(str(r) for r in getattr(context, "tool_results", []) or [])
    answer_text = context.result.text if context.result else ""
    answer_numbers = set(NUMBER_PATTERN.findall(answer_text))
    grounded_numbers = set(NUMBER_PATTERN.findall(tool_call_results_text))
    ungrounded = answer_numbers - grounded_numbers
    if ungrounded:
        # A number appeared in the answer that wasn't present in any tool result this turn.
        # Overwrite with a safe refusal rather than let a possibly-hallucinated number reach the UI.
        context.result.text = (
            "I don't have a verified figure for that from the connected data sources. "
            "Try rephrasing, or check the Data Sources tab for what's currently covered."
        )
```

Notes: `context.tool_results` / `context.result` field names above are written to match the documented `AgentRunContext` shape as closely as current search results confirm — **verify the exact attribute names against the installed version** with `python -c "from agent_framework import AgentRunContext; help(AgentRunContext)"` before finalizing, and adjust the two `getattr`/attribute lookups accordingly. The regex-diff approach itself (numbers in the answer must be a subset of numbers seen in tool results this turn) is intentionally simple — don't build anything more elaborate than this for the time available.

Additional guardrails:
- Rate/size limits on `restricted_web_search` (e.g. max 5 calls per chat turn) so a single confused query can't spiral into excessive fetching.
- Every chatbot and NL-search response must render its sources using the same inline hover/expandable affordance from Phase 1 (the "ⓘ" tooltip/accordion pattern), not just mention the source in prose — a chat answer with a number should carry the same clickable, always-visible-on-hover source badge as the dashboard cards it's citing, since the underlying data is the same table.

## Deployment: rebuild the same `my-bharat` Docker image

No new image name, no Dockerfile rewrite — you're extending the same container from Phase 1 with new dependencies and files, then rebuilding it.

1. Add `agent-framework`, the provider-specific extras your `LLM_PROVIDER` choices need (check current PyPI — e.g. `agent-framework-anthropic` may be a separate package from the core `agent-framework` install; verify the exact install command against the current package docs rather than assuming), `python-dotenv`, and your chosen search-provider SDK to `requirements.txt`.
2. Add the new tool modules under `agent/` (e.g. `agent/tools.py`, `agent/chat_agent.py`), `common/llm_factory.py`, and a new Gradio tab in `ui/chatbot.py`, wired into the same `gr.Blocks` app from Phase 1.
3. Add the new required variables to `.env.example` (documented, no real values) and to your local, git-ignored `.env`: `LLM_PROVIDER`, `LLM_MODEL` (optional, applies to whichever provider is selected), and whichever of `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` matches your chosen provider, plus `SEARCH_PROVIDER_API_KEY`. Never bake real keys into the image — pass them at `docker run` time (`--env-file .env` or `-e KEY=value`), exactly the case `load_dotenv(override=False)` is built to defer to.
4. Rebuild and re-run the image:

```bash
docker build -t my-bharat:latest .
docker run --rm -p 8000:8000 --env-file .env my-bharat:latest
```

5. Watch the build output for a clean `pip install` of the new dependencies, and watch the container's stdout on startup for any provider/config errors (e.g. a missing API key raising the `ValueError` from `common/llm_factory.py`) before considering this done.
6. Smoke-test against the running container: ask the chatbot "What is India's rank on the Human Development Index?" at `http://localhost:8000` and confirm the answer includes a real number with a visible, correct source — this is your end-to-end proof the grounding rule above is actually enforced, not just documented.
7. If you're pushing the updated image to a registry (optional, same as Phase 1), re-tag and push it the same way: `docker tag my-bharat:latest <registry>/<namespace>/my-bharat:latest && docker push <registry>/<namespace>/my-bharat:latest`.
