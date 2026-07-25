"""Smoke tests: each source returns >0 rows for IND.

Run with:  uv run pytest tests/test_ingestion.py -v
"""
import pytest

from common.hocon_config import load_sources
from ingestion.worldbank import fetch_worldbank
from ingestion.who_gho import fetch_who
from ingestion.owid import fetch_owid


@pytest.fixture(scope="module")
def sources():
    return load_sources()


def test_worldbank_gdp_growth_ind(sources):
    wb = sources["sources"]["worldbank"]
    rows = fetch_worldbank(
        indicator_id="gdp_growth",
        source_code="NY.GDP.MKTP.KD.ZG",
        iso3="IND",
        base_url=wb["base_url"],
        call_pattern=wb["call_pattern"],
        source_name=wb["display_name"],
        docs_url=wb["docs_url"],
    )
    assert len(rows) > 0, "World Bank gdp_growth returned 0 rows for IND"
    assert all(r.country_iso3 == "IND" for r in rows)
    assert all(r.value is not None for r in rows)
    assert all(r.source_name == wb["display_name"] for r in rows)
    assert all(r.source_url for r in rows)
    assert all(r.retrieved_at for r in rows)


def test_worldbank_internet_penetration_ind(sources):
    wb = sources["sources"]["worldbank"]
    rows = fetch_worldbank(
        indicator_id="internet_penetration",
        source_code="IT.NET.USER.ZS",
        iso3="IND",
        base_url=wb["base_url"],
        call_pattern=wb["call_pattern"],
        source_name=wb["display_name"],
        docs_url=wb["docs_url"],
    )
    assert len(rows) > 0, "World Bank internet_penetration returned 0 rows for IND"


def test_who_life_expectancy_ind(sources):
    who = sources["sources"]["who_gho"]
    rows = fetch_who(
        indicator_id="life_expectancy_who",
        source_code="WHOSIS_000001",
        iso3="IND",
        base_url=who["base_url"],
        call_pattern=who["call_pattern"],
        source_name=who["display_name"],
        docs_url=who["docs_url"],
    )
    assert len(rows) > 0, "WHO WHOSIS_000001 returned 0 rows for IND"
    assert all(r.country_iso3 == "IND" for r in rows)
    assert all(r.value is not None for r in rows)


def test_owid_hdi_ind(sources):
    owid = sources["sources"]["owid"]
    rows = fetch_owid(
        indicator_id="hdi",
        source_slug="human-development-index",
        iso3="IND",
        base_url=owid["base_url"],
        call_pattern=owid["call_pattern"],
        metadata_pattern=owid["metadata_pattern"],
        source_name=owid["display_name"],
        docs_url=owid["docs_url"],
    )
    assert len(rows) > 0, "OWID human-development-index returned 0 rows for IND"
    assert all(r.country_iso3 == "IND" for r in rows)


def test_owid_happiness_ind(sources):
    owid = sources["sources"]["owid"]
    rows = fetch_owid(
        indicator_id="happiness_index",
        source_slug="happiness-cantril-ladder",
        iso3="IND",
        base_url=owid["base_url"],
        call_pattern=owid["call_pattern"],
        metadata_pattern=owid["metadata_pattern"],
        source_name=owid["display_name"],
        docs_url=owid["docs_url"],
    )
    assert len(rows) > 0, "OWID happiness-cantril-ladder returned 0 rows for IND"


def test_all_observations_have_provenance(sources):
    """Every observation must carry source_name, source_url, retrieved_at."""
    wb = sources["sources"]["worldbank"]
    rows = fetch_worldbank(
        indicator_id="life_expectancy_wb",
        source_code="SP.DYN.LE00.IN",
        iso3="IND",
        base_url=wb["base_url"],
        call_pattern=wb["call_pattern"],
        source_name=wb["display_name"],
        docs_url=wb["docs_url"],
    )
    for r in rows:
        assert r.source_name, f"Missing source_name on {r}"
        assert r.source_url, f"Missing source_url on {r}"
        assert r.retrieved_at, f"Missing retrieved_at on {r}"
