"""HTTP client for the AI chatbot API endpoints.

This is the ONLY way ui/ reaches the agent layer — no direct imports of
agent/, data/db.py, or ingestion/* are permitted in the ui layer.
Follows the same pattern as ui/api_client.py.
"""
import logging
from typing import Any, Optional

import httpx

from ui.api_client import API_BASE_URL

logger = logging.getLogger(__name__)

# LLM-backed endpoints can take significantly longer than regular API calls.
# Use a generous read timeout while keeping a short connect timeout.
_AGENT_TIMEOUT = httpx.Timeout(connect=5.0, read=120.0, write=10.0, pool=5.0)


def _post(path: str, payload: dict) -> Optional[Any]:
    url = f"{API_BASE_URL}{path}"
    try:
        resp = httpx.post(url, json=payload, timeout=_AGENT_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        logger.error("Agent API POST %s failed: %s", url, exc)
        return None


def _get(path: str, params: Optional[dict] = None) -> Optional[Any]:
    url = f"{API_BASE_URL}{path}"
    try:
        resp = httpx.get(url, params=params, timeout=_AGENT_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        logger.error("Agent API GET %s failed: %s", url, exc)
        return None


def create_session() -> str:
    """Create a new chat session on the server; return its session_id."""
    data = _post("/api/chat/session", {})
    return data["session_id"] if data else ""


def send_message(session_id: str, message: str) -> dict:
    """Send a message and return {answer, sources, grounded}."""
    data = _post("/api/chat", {"session_id": session_id, "message": message})
    return data or {"answer": "⚠️ Failed to reach the AI backend.", "sources": [], "grounded": False}


def nl_search(query: str, country_iso3: str = "IND") -> dict:
    """Resolve a natural-language query to an indicator + data."""
    data = _post("/api/nl_search", {"query": query, "country_iso3": country_iso3})
    return data or {"matched": False}


def get_report_card(category: str, iso3: str = "IND") -> dict:
    """Request an AI-generated report card for a category."""
    return _get(f"/api/report_card/{category}", params={"iso3": iso3}) or {}


def get_prediction(indicator_id: str, iso3: str = "IND") -> dict:
    """Request a trend prediction for an indicator."""
    return _get(f"/api/predict/{indicator_id}/{iso3}") or {}
