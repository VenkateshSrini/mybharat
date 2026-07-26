"""FastAPI routers — the ONLY layer allowed to import data/db.py.

Layering: imports from common/, data/db.py, api/schemas.py, and
ingestion/pipeline.py (for the /api/refresh endpoint) only.
"""
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

import numpy as np
from fastapi import APIRouter, Header, HTTPException, Query

from api.schemas import (
    CategoryResponse,
    ChatRequest,
    ChatResponse,
    CompareResponse,
    CompareRow,
    CountryLatest,
    HistorySeries,
    IndicatorMeta,
    NLSearchRequest,
    NLSearchResponse,
    ObservationOut,
    PredictionResponse,
    ReportCardResponse,
    RefreshSummary,
    SourceInfo,
    SourcesResponse,
)
from common.hocon_config import load_indicators
from data import db
from ingestion.pipeline import run_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

# Load indicator registry once at import time
_INDICATORS_CFG = load_indicators()["indicators"]

# ── Agent session store (in-memory, per process) ───────────────────────────────
# Maps session_id → {"session": AgentSession, "turn_count": int}
# Lazily populated on first /api/chat call per session_id.
_AGENT_SESSIONS: dict[str, dict] = {}
_MAX_HISTORY_TURNS = 6  # create a fresh session after this many turns


def _get_agent():
    """Lazy-import and singleton for the Agent instance."""
    if not hasattr(_get_agent, "_instance"):
        from agent.chat_agent import build_agent
        _get_agent._instance = build_agent()
    return _get_agent._instance


def _row_to_obs(row) -> ObservationOut:
    return ObservationOut(
        indicator_id=row["indicator_id"],
        country_iso3=row["country_iso3"],
        year=row["year"],
        value=row["value"],
        source_name=row["source_name"],
        source_url=row["source_url"],
        source_last_updated=row["source_last_updated"],
        retrieved_at=row["retrieved_at"],
    )


# ── Phase 1 routes (unchanged) ─────────────────────────────────────────────────

@router.get("/indicators", response_model=list[IndicatorMeta])
def list_indicators():
    """Return all indicators from the HOCON registry with metadata."""
    result: list[IndicatorMeta] = []
    for ind_id, cfg in _INDICATORS_CFG.items():
        hib = cfg.get("higher_is_better")
        result.append(
            IndicatorMeta(
                id=ind_id,
                label=cfg["label"],
                category=cfg["category"],
                unit=cfg["unit"],
                source=cfg["source"],
                higher_is_better=bool(hib) if hib is not None else None,
            )
        )
    return result


@router.get("/country/{iso3}", response_model=CountryLatest)
def country_latest(iso3: str):
    """Latest value for every indicator for one country."""
    iso3 = iso3.upper()
    rows = db.get_latest_for_country(iso3)
    return CountryLatest(
        iso3=iso3,
        observations=[_row_to_obs(r) for r in rows],
    )


@router.get("/history/{indicator_id}/{iso3}", response_model=HistorySeries)
def indicator_history(indicator_id: str, iso3: str):
    """Full time series for one indicator/country."""
    iso3 = iso3.upper()
    rows = db.get_history(indicator_id, iso3)
    return HistorySeries(
        indicator_id=indicator_id,
        iso3=iso3,
        series=[_row_to_obs(r) for r in rows],
    )


@router.get("/compare", response_model=CompareResponse)
def compare_countries(
    indicator: str = Query(..., description="Indicator ID"),
    countries: str = Query(..., description="Comma-separated ISO3 codes"),
):
    """Latest values across countries for one indicator (for comparison and choropleth)."""
    iso3_list = [c.strip().upper() for c in countries.split(",") if c.strip()]
    rows = db.get_latest_for_indicator(indicator)
    filtered = [r for r in rows if r["country_iso3"] in iso3_list] if iso3_list else rows
    return CompareResponse(
        indicator_id=indicator,
        rows=[
            CompareRow(
                country_iso3=r["country_iso3"],
                year=r["year"],
                value=r["value"],
                source_name=r["source_name"],
                source_url=r["source_url"],
                retrieved_at=r["retrieved_at"],
            )
            for r in filtered
        ],
    )


@router.get("/worldmap/{indicator_id}", response_model=CompareResponse)
def worldmap_data(indicator_id: str):
    """Latest values for ALL countries for one indicator (powers the choropleth)."""
    rows = db.get_latest_for_indicator(indicator_id)
    return CompareResponse(
        indicator_id=indicator_id,
        rows=[
            CompareRow(
                country_iso3=r["country_iso3"],
                year=r["year"],
                value=r["value"],
                source_name=r["source_name"],
                source_url=r["source_url"],
                retrieved_at=r["retrieved_at"],
            )
            for r in rows
        ],
    )


@router.get("/category/{category}", response_model=CategoryResponse)
def category_data(category: str, iso3: str = Query("IND", description="ISO3 country code")):
    """All indicators in a category with latest values for a country."""
    iso3 = iso3.upper()
    category_ids = [
        ind_id
        for ind_id, cfg in _INDICATORS_CFG.items()
        if cfg["category"] == category
    ]
    all_rows = db.get_latest_for_country(iso3)
    obs = [_row_to_obs(r) for r in all_rows if r["indicator_id"] in category_ids]
    return CategoryResponse(category=category, iso3=iso3, observations=obs)


@router.get("/sources", response_model=SourcesResponse)
def list_sources():
    """Distinct list of every source used, with URLs, for the Data Sources page."""
    rows = db.get_sources()
    return SourcesResponse(
        sources=[SourceInfo(source_name=r["source_name"], source_url=r["source_url"]) for r in rows]
    )


@router.post("/refresh", response_model=RefreshSummary)
def refresh_data(x_refresh_token: Optional[str] = Header(default=None)):
    """Re-run the ingestion pipeline synchronously; protected by REFRESH_TOKEN header."""
    refresh_token = os.getenv("REFRESH_TOKEN", "")
    if refresh_token and x_refresh_token != refresh_token:
        raise HTTPException(status_code=403, detail="Invalid or missing X-Refresh-Token header")

    try:
        summary = run_pipeline()
        return RefreshSummary(
            worldbank=summary.get("worldbank", 0),
            who_gho=summary.get("who_gho", 0),
            owid=summary.get("owid", 0),
            total=summary.get("total", 0),
            started_at=summary.get("started_at", ""),
            finished_at=summary.get("finished_at", ""),
        )
    except Exception as exc:
        logger.error("Refresh failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ── Phase 2: AI chat endpoint ──────────────────────────────────────────────────

@router.post("/chat/session")
def create_chat_session() -> dict:
    """Create a new chat session and return its session_id."""
    session_id = str(uuid.uuid4())
    _AGENT_SESSIONS[session_id] = {"session": None, "turn_count": 0}
    return {"session_id": session_id}


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Send a message to the AI agent and get a grounded, source-cited answer."""
    from agent.grounding import _current_run_tool_results, run_grounding_check
    from agent.tools import _reset_web_search_counter

    agent = _get_agent()
    session_id = request.session_id

    # Initialise session record if not seen before (e.g. client created one externally)
    if session_id not in _AGENT_SESSIONS:
        _AGENT_SESSIONS[session_id] = {"session": None, "turn_count": 0}

    record = _AGENT_SESSIONS[session_id]

    # Refresh session after MAX_HISTORY_TURNS to bound token cost
    if record["session"] is None or record["turn_count"] >= _MAX_HISTORY_TURNS:
        record["session"] = agent.create_session()
        record["turn_count"] = 0

    session = record["session"]

    # Set up per-request tool-result capture
    tool_results: list[str] = []
    token = _current_run_tool_results.set(tool_results)
    _reset_web_search_counter()

    try:
        result = await agent.run(request.message, session=session)
    except Exception as exc:
        logger.error("Agent run failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Agent error: {exc}") from exc
    finally:
        _current_run_tool_results.reset(token)

    record["turn_count"] += 1

    answer_raw = result.text if result else ""
    grounded_answer = run_grounding_check(answer_raw, tool_results)
    was_grounded = grounded_answer == answer_raw

    # Extract structured source list from tool results for the UI badge
    sources = _extract_sources(tool_results)

    return ChatResponse(
        session_id=session_id,
        answer=grounded_answer,
        sources=sources,
        grounded=was_grounded,
    )


def _extract_sources(tool_results: list[str]) -> list[dict]:
    """Parse source metadata out of captured tool result strings."""
    import ast
    sources: list[dict] = []
    seen: set[str] = set()

    for raw in tool_results:
        try:
            parsed = ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            continue

        items = parsed if isinstance(parsed, list) else [parsed]
        for item in items:
            if not isinstance(item, dict):
                continue
            url = item.get("source_url", "")
            if url and url not in seen:
                seen.add(url)
                sources.append({
                    "source_name": item.get("source_name", ""),
                    "source_url": url,
                    "source_type": item.get("source_type", "verified_db"),
                    "retrieved_at": item.get("retrieved_at", item.get("fetched_at", "")),
                })

    return sources


# ── Phase 2: Natural language search ──────────────────────────────────────────

@router.post("/nl_search", response_model=NLSearchResponse)
def nl_search(request: NLSearchRequest):
    """Resolve a natural-language query to an indicator and return its data."""
    from agent.tools import search_indicators, get_indicator_value

    matches = search_indicators(request.query)
    if not matches:
        return NLSearchResponse(
            indicator_id=None, label=None, matched=False,
            observation=None, history=[],
        )

    best = matches[0]
    ind_id = best["indicator_id"]
    iso3 = request.country_iso3.upper()

    latest = get_indicator_value(ind_id, iso3)
    obs: Optional[ObservationOut] = None
    if latest.get("found"):
        rows = db.get_history(ind_id, iso3)
        matched_rows = [r for r in rows if r["year"] == latest["year"]]
        if matched_rows:
            obs = _row_to_obs(matched_rows[0])

    history_rows = db.get_history(ind_id, iso3)
    history = [_row_to_obs(r) for r in sorted(history_rows, key=lambda r: r["year"])[-20:]]

    return NLSearchResponse(
        indicator_id=ind_id,
        label=best["label"],
        matched=True,
        observation=obs,
        history=history,
    )


# ── Phase 2: AI-generated report card ─────────────────────────────────────────

@router.get("/report_card/{category}", response_model=ReportCardResponse)
async def report_card(category: str, iso3: str = Query("IND")):
    """Generate an AI narrative report card for all indicators in a category."""
    iso3 = iso3.upper()
    category_ids = [
        ind_id for ind_id, cfg in _INDICATORS_CFG.items()
        if cfg["category"] == category
    ]
    if not category_ids:
        raise HTTPException(status_code=404, detail=f"Category '{category}' not found.")

    all_rows = db.get_latest_for_country(iso3)
    obs = [_row_to_obs(r) for r in all_rows if r["indicator_id"] in category_ids]

    if not obs:
        raise HTTPException(status_code=404, detail=f"No data for category '{category}' / '{iso3}'.")

    # Build a structured summary string for the LLM (numbers only, no prose)
    data_summary = "; ".join(
        f"{o.indicator_id}={o.value} {_INDICATORS_CFG.get(o.indicator_id, {}).get('unit','')} "
        f"({o.year}, source: {o.source_name})"
        for o in obs
        if o.value is not None
    )

    prompt = (
        f"Write a concise 3-sentence report card for India's {category} indicators. "
        f"Use only these verified figures — do not add any numbers not in this list: {data_summary}. "
        f"Cite the source for each figure mentioned."
    )

    try:
        from agent.grounding import _current_run_tool_results, run_grounding_check
        tool_results: list[str] = [data_summary]  # treat the data as a tool result
        token = _current_run_tool_results.set(tool_results)
        agent = _get_agent()
        session = agent.create_session()
        result = await agent.run(prompt, session=session)
        _current_run_tool_results.reset(token)
        narrative = run_grounding_check(result.text if result else "", tool_results)
    except Exception as exc:
        logger.error("Report card generation failed: %s", exc)
        narrative = f"Narrative generation failed: {exc}"

    return ReportCardResponse(
        category=category,
        iso3=iso3,
        narrative=narrative,
        observations=obs,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


# ── Phase 2: Ranking prediction ────────────────────────────────────────────────

@router.get("/predict/{indicator_id}/{iso3}", response_model=PredictionResponse)
async def predict_ranking(indicator_id: str, iso3: str):
    """Extrapolate the next value for an indicator using linear trend (numpy polyfit).

    The LLM is used only to generate a caveat-laden narrative around the
    deterministically computed number — it never invents the figure itself.
    """
    iso3 = iso3.upper()
    rows = db.get_history(indicator_id, iso3)
    valid = [(r["year"], r["value"]) for r in rows if r["value"] is not None]
    if len(valid) < 2:
        raise HTTPException(
            status_code=404,
            detail=f"Not enough data to predict for '{indicator_id}' / '{iso3}'.",
        )

    years = np.array([v[0] for v in valid], dtype=float)
    values = np.array([v[1] for v in valid], dtype=float)
    coeffs = np.polyfit(years, values, 1)
    predict_year = int(years[-1]) + 1
    predicted_value = round(float(np.polyval(coeffs, predict_year)), 3)

    last_row = max(rows, key=lambda r: r["year"])
    ind_meta = _INDICATORS_CFG.get(indicator_id, {})
    unit = ind_meta.get("unit", "")
    label = ind_meta.get("label", indicator_id)

    narrative_prompt = (
        f"In one sentence, describe the predicted trend for {label} in {iso3}: "
        f"the most recent value is {last_row['value']} {unit} in {last_row['year']}, "
        f"and a linear extrapolation predicts {predicted_value} {unit} in {predict_year}. "
        f"Include a clear caveat that this is a simple linear projection and not a forecast."
    )

    try:
        agent = _get_agent()
        session = agent.create_session()
        result = await agent.run(narrative_prompt, session=session)
        narrative = result.text if result else ""
    except Exception as exc:
        logger.error("Prediction narrative failed: %s", exc)
        narrative = (
            f"Linear projection: {label} in {iso3} is estimated at "
            f"{predicted_value} {unit} by {predict_year} "
            f"(simple trend extrapolation — not a forecast)."
        )

    return PredictionResponse(
        indicator_id=indicator_id,
        iso3=iso3,
        last_known_year=int(last_row["year"]),
        last_known_value=float(last_row["value"]),
        predicted_year=predict_year,
        predicted_value=predicted_value,
        method="linear_polyfit",
        narrative=narrative,
        source_name=last_row["source_name"],
        source_url=last_row["source_url"],
    )

