"""FastAPI routers — the ONLY layer allowed to import data/db.py.

Layering: imports from common/, data/db.py, api/schemas.py, and
ingestion/pipeline.py (for the /api/refresh endpoint) only.
"""
import logging
import os
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Query

from api.schemas import (
    CategoryResponse,
    CompareResponse,
    CompareRow,
    CountryLatest,
    HistorySeries,
    IndicatorMeta,
    ObservationOut,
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
    # Read token at request time so env-var changes take effect without restart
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
