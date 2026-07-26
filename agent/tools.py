"""Agent tools — the single place that calls data/db.py for agent purposes.

Layering: imports from data/db.py and common/ only.
The Gradio UI never imports this module directly; it goes through /api/chat.

Every tool calls capture_tool_result() before returning so the grounding
guardrail in agent/grounding.py can verify numeric claims in the LLM's answer.
"""
import logging
import os
from datetime import datetime, timezone
from urllib.parse import urlparse

from common.hocon_config import load_indicators, load_sources
from data import db
from agent.grounding import capture_tool_result

logger = logging.getLogger(__name__)

_IND_CFG = load_indicators()["indicators"]
_SOURCES_CFG = load_sources()
_ALLOWED_DOMAINS: list[str] = list(_SOURCES_CFG.get("trusted_web_domains", []))

# Max web-search calls per agent turn — rate/size guard
_MAX_WEB_SEARCHES_PER_TURN = 5
_web_search_count = 0  # reset per request in the API route


def _reset_web_search_counter() -> None:
    global _web_search_count
    _web_search_count = 0


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── Tool 1: single indicator value ────────────────────────────────────────────

def get_indicator_value(
    indicator_id: str,
    country_iso3: str,
    year: int | None = None,
) -> dict:
    """Look up a single indicator value from the verified database.

    Returns {value, unit, year, source_name, source_url, retrieved_at} or
    {found: False} if not present — the agent MUST say it doesn't know
    rather than guess when this returns found: False.
    """
    rows = db.get_history(indicator_id, country_iso3.upper())
    if not rows:
        result = {"found": False, "indicator_id": indicator_id, "country_iso3": country_iso3}
        capture_tool_result(result)
        return result

    if year is not None:
        matching = [r for r in rows if r["year"] == year]
        row = matching[0] if matching else None
    else:
        row = max(rows, key=lambda r: r["year"])

    if row is None:
        result = {"found": False, "indicator_id": indicator_id, "country_iso3": country_iso3, "requested_year": year}
        capture_tool_result(result)
        return result

    ind_meta = _IND_CFG.get(indicator_id, {})
    result = {
        "found": True,
        "indicator_id": indicator_id,
        "label": ind_meta.get("label", indicator_id),
        "country_iso3": country_iso3.upper(),
        "value": row["value"],
        "unit": ind_meta.get("unit", ""),
        "year": row["year"],
        "source_name": row["source_name"],
        "source_url": row["source_url"],
        "retrieved_at": row["retrieved_at"],
        "source_type": "verified_db",
    }
    capture_tool_result(result)
    return result


# ── Tool 2: full time series ───────────────────────────────────────────────────

def get_indicator_history(indicator_id: str, country_iso3: str) -> list[dict]:
    """Full time series for one indicator/country, for trend/prediction questions.

    Returns up to the last 20 years of data, each entry with
    {year, value, unit, source_name, source_url, retrieved_at}.
    """
    rows = db.get_history(indicator_id, country_iso3.upper())
    if not rows:
        result: list[dict] = []
        capture_tool_result(result)
        return result

    ind_meta = _IND_CFG.get(indicator_id, {})
    unit = ind_meta.get("unit", "")

    # Cap to last 20 years unless caller requests wider range
    sorted_rows = sorted(rows, key=lambda r: r["year"])[-20:]

    result = [
        {
            "year": r["year"],
            "value": r["value"],
            "unit": unit,
            "source_name": r["source_name"],
            "source_url": r["source_url"],
            "retrieved_at": r["retrieved_at"],
            "source_type": "verified_db",
        }
        for r in sorted_rows
    ]
    capture_tool_result(result)
    return result


# ── Tool 3: cross-country comparison ──────────────────────────────────────────

def compare_countries(indicator_id: str, countries: list[str]) -> list[dict]:
    """Latest values for one indicator across multiple countries, for comparison.

    Returns a list of {country_iso3, value, unit, year, source_name, source_url}.
    """
    all_rows = db.get_latest_for_indicator(indicator_id)
    iso3_set = {c.strip().upper() for c in countries}
    filtered = [r for r in all_rows if r["country_iso3"] in iso3_set] if iso3_set else all_rows

    ind_meta = _IND_CFG.get(indicator_id, {})
    unit = ind_meta.get("unit", "")

    result = [
        {
            "country_iso3": r["country_iso3"],
            "value": r["value"],
            "unit": unit,
            "year": r["year"],
            "source_name": r["source_name"],
            "source_url": r["source_url"],
            "retrieved_at": r["retrieved_at"],
            "source_type": "verified_db",
        }
        for r in filtered
        if r["value"] is not None
    ]
    capture_tool_result(result)
    return result


# ── Tool 4: natural-language indicator search ──────────────────────────────────

def search_indicators(query: str) -> list[dict]:
    """Fuzzy-match a natural language phrase against the indicator registry labels.

    This powers 'Show India's innovation ranking' style NL search — resolve
    the phrase to an indicator_id via this tool, THEN call get_indicator_value.
    Do not let the model answer from its own knowledge of what indices exist.
    Returns [{indicator_id, label, category, unit, score}] sorted by relevance.
    """
    q = query.lower().strip()
    matches: list[dict] = []

    for ind_id, cfg in _IND_CFG.items():
        label = cfg.get("label", "").lower()
        category = cfg.get("category", "").lower()
        _aliases_list = cfg.get("aliases", []) or []
        aliases = " ".join(str(v) for v in _aliases_list).lower()

        score = 0
        if q in ind_id.lower():
            score += 3
        if q in label:
            score += 3
        if q in category:
            score += 1
        if aliases and q in aliases:
            score += 2
        # Partial word matching
        for word in q.split():
            if len(word) > 2:
                if word in label:
                    score += 1
                if word in ind_id.lower():
                    score += 1

        if score > 0:
            matches.append({
                "indicator_id": ind_id,
                "label": cfg.get("label", ind_id),
                "category": cfg.get("category", ""),
                "unit": cfg.get("unit", ""),
                "score": score,
            })

    matches.sort(key=lambda x: x["score"], reverse=True)
    result = matches[:10]
    capture_tool_result(result)
    return result


# ── Tool 5: restricted web search (deferred indicators only) ──────────────────

def restricted_web_search(query: str, indicator_hint: str) -> dict:
    """ONLY for indicators listed in data/deferred_indicators.md.

    Searches a fixed allowlist of trusted domains and returns
    {value, snippet, source_url, fetched_at} or {found: False}.
    Successful results are cached back into the observations table so the
    next query is answered from the database, not the web.
    Rate-limited to 5 calls per chat turn.
    """
    global _web_search_count
    if _web_search_count >= _MAX_WEB_SEARCHES_PER_TURN:
        result = {
            "found": False,
            "reason": "Web search rate limit reached for this turn (max 5 calls).",
        }
        capture_tool_result(result)
        return result

    api_key = os.environ.get("SEARCH_PROVIDER_API_KEY", "")
    if not api_key:
        result = {"found": False, "reason": "SEARCH_PROVIDER_API_KEY not configured."}
        capture_tool_result(result)
        return result

    _web_search_count += 1

    try:
        from tavily import TavilyClient  # type: ignore[import]

        client = TavilyClient(api_key=api_key)
        response = client.search(
            query=query,
            include_domains=_ALLOWED_DOMAINS,
            max_results=3,
        )
        results = response.get("results", [])
    except Exception as exc:
        logger.warning("Tavily search failed: %s", exc)
        result = {"found": False, "reason": str(exc)}
        capture_tool_result(result)
        return result

    # Post-filter: only pass through results whose URL hostname is in ALLOWED_DOMAINS
    trusted = [
        r for r in results
        if any(
            urlparse(r.get("url", "")).hostname == d
            or (urlparse(r.get("url", "")).hostname or "").endswith("." + d)
            for d in _ALLOWED_DOMAINS
        )
    ]

    if not trusted:
        result = {"found": False, "reason": "No results from trusted domains."}
        capture_tool_result(result)
        return result

    best = trusted[0]
    fetched_at = _now_utc()
    result = {
        "found": True,
        "snippet": best.get("content", ""),
        "source_url": best.get("url", ""),
        "source_name": "web:" + (urlparse(best.get("url", "")).hostname or "unknown"),
        "fetched_at": fetched_at,
        "source_type": "web_search",
    }
    capture_tool_result(result)

    # Cache back into the DB so future queries are free and deterministic
    _cache_web_result_to_db(indicator_hint, result, fetched_at)

    return result


def _cache_web_result_to_db(indicator_hint: str, result: dict, fetched_at: str) -> None:
    """Write a successfully fetched web result back into the observations table."""
    import re
    numbers = re.findall(r"\d[\d,.]*", result.get("snippet", ""))
    if not numbers:
        return
    try:
        value = float(numbers[0].replace(",", ""))
    except ValueError:
        return

    obs = db.Observation(
        indicator_id=indicator_hint or "web_deferred",
        country_iso3="IND",
        year=datetime.now(timezone.utc).year,
        value=value,
        source_name=result["source_name"],
        source_url=result["source_url"],
        source_last_updated=None,
        retrieved_at=fetched_at,
    )
    try:
        db.upsert_observations([obs])
    except Exception as exc:
        logger.warning("Failed to cache web result to DB: %s", exc)
