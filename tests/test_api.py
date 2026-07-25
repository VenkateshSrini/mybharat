"""API route tests — verify shapes match Pydantic schemas.

Run with:  uv run pytest tests/test_api.py -v
These tests use FastAPI's TestClient (in-process, no server needed).
"""
import os
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    from app import fastapi_app
    return TestClient(fastapi_app)


def test_get_indicators(client):
    resp = client.get("/api/indicators")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    # Must have at least 35 indicators
    assert len(data) >= 35
    # Each entry must have the required fields
    for item in data:
        assert "id" in item
        assert "label" in item
        assert "category" in item
        assert "unit" in item
        assert "source" in item


def test_get_indicators_all_sources_valid(client):
    """Every indicator's source field must be one of the three verified sources."""
    valid_sources = {"worldbank", "who_gho", "owid"}
    resp = client.get("/api/indicators")
    for item in resp.json():
        assert item["source"] in valid_sources, (
            f"Indicator '{item['id']}' has unknown source '{item['source']}'"
        )


def test_get_country_latest(client):
    resp = client.get("/api/country/IND")
    assert resp.status_code == 200
    data = resp.json()
    assert data["iso3"] == "IND"
    assert "observations" in data
    # Each observation must carry provenance
    for obs in data["observations"]:
        assert obs["source_name"]
        assert obs["source_url"]
        assert obs["retrieved_at"]


def test_get_history(client):
    resp = client.get("/api/history/gdp_growth/IND")
    assert resp.status_code == 200
    data = resp.json()
    assert data["indicator_id"] == "gdp_growth"
    assert data["iso3"] == "IND"
    assert "series" in data


def test_get_compare(client):
    resp = client.get("/api/compare", params={"indicator": "gdp_growth", "countries": "IND,CHN,USA"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["indicator_id"] == "gdp_growth"
    assert "rows" in data


def test_get_worldmap(client):
    resp = client.get("/api/worldmap/gdp_growth")
    assert resp.status_code == 200
    data = resp.json()
    assert data["indicator_id"] == "gdp_growth"
    assert "rows" in data


def test_get_category(client):
    resp = client.get("/api/category/economy", params={"iso3": "IND"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["category"] == "economy"
    assert data["iso3"] == "IND"


def test_get_sources(client):
    resp = client.get("/api/sources")
    assert resp.status_code == 200
    data = resp.json()
    assert "sources" in data


def test_refresh_requires_token(client):
    """POST /api/refresh with REFRESH_TOKEN set but no/wrong header → 403."""
    original = os.environ.get("REFRESH_TOKEN")
    os.environ["REFRESH_TOKEN"] = "secret-test-token-xyz"
    try:
        # No header → must be rejected
        resp = client.post("/api/refresh")
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}"

        # Wrong header → must be rejected
        resp2 = client.post("/api/refresh", headers={"X-Refresh-Token": "wrong"})
        assert resp2.status_code == 403

        # Correct header + mocked pipeline → returns 200 with summary shape
        mock_summary = {
            "worldbank": 10, "who_gho": 5, "owid": 3, "total": 18,
            "started_at": "2026-01-01T00:00:00+00:00",
            "finished_at": "2026-01-01T00:00:10+00:00",
        }
        with patch("api.routes.run_pipeline", return_value=mock_summary):
            resp3 = client.post("/api/refresh", headers={"X-Refresh-Token": "secret-test-token-xyz"})
        assert resp3.status_code == 200
        body = resp3.json()
        assert body["total"] == 18
        assert "started_at" in body
    finally:
        if original is None:
            del os.environ["REFRESH_TOKEN"]
        else:
            os.environ["REFRESH_TOKEN"] = original
