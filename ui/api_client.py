"""HTTP client wrapper around API_BASE_URL.

This is the ONLY way ui/ reaches data — no direct imports of data/db.py
or ingestion/* are permitted in the ui layer.
"""
import logging
import os
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:7860")
_TIMEOUT = 20.0


def _get(path: str, params: Optional[dict] = None) -> Any:
    url = f"{API_BASE_URL}{path}"
    try:
        resp = httpx.get(url, params=params, timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        logger.error("API GET %s failed: %s", url, exc)
        return None


def get_indicators() -> list[dict]:
    return _get("/api/indicators") or []


def get_country_latest(iso3: str) -> dict:
    return _get(f"/api/country/{iso3}") or {"iso3": iso3, "observations": []}


def get_history(indicator_id: str, iso3: str) -> dict:
    return _get(f"/api/history/{indicator_id}/{iso3}") or {"indicator_id": indicator_id, "iso3": iso3, "series": []}


def get_compare(indicator_id: str, countries: list[str]) -> dict:
    return _get("/api/compare", params={"indicator": indicator_id, "countries": ",".join(countries)}) or {"indicator_id": indicator_id, "rows": []}


def get_worldmap(indicator_id: str) -> dict:
    return _get(f"/api/worldmap/{indicator_id}") or {"indicator_id": indicator_id, "rows": []}


def get_category(category: str, iso3: str = "IND") -> dict:
    return _get(f"/api/category/{category}", params={"iso3": iso3}) or {"category": category, "iso3": iso3, "observations": []}


def get_sources() -> list[dict]:
    data = _get("/api/sources")
    return data.get("sources", []) if data else []
