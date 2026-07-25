"""Ingestion pipeline: orchestrates all sources → writes to the SQLite snapshot.

Validates at startup that every indicator's `source` field resolves to a key
in sources.hocon; fails loudly if not.

Layering: may import from common/ and data/db.py only (plus the sibling
ingestion fetchers — they share the same package).
"""
import logging
from datetime import datetime, timezone
from typing import Optional

from common.hocon_config import load_sources, load_indicators
from data.db import Observation, init_db, upsert_observations
from ingestion.worldbank import fetch_worldbank
from ingestion.who_gho import fetch_who
from ingestion.owid import fetch_owid

logger = logging.getLogger(__name__)

_FETCH_ALL_COUNTRIES = True  # fetch all countries so world-map / compare tabs have data


def _validate_config(indicators_cfg, sources_cfg) -> None:
    """Fail loudly if any indicator references a source not in sources.hocon."""
    valid_sources = set(sources_cfg["sources"].keys())
    errors: list[str] = []
    for ind_id, ind_cfg in indicators_cfg["indicators"].items():
        src = ind_cfg.get("source")
        if src not in valid_sources:
            errors.append(f"Indicator '{ind_id}' references unknown source '{src}'")
    if errors:
        raise ValueError("Config validation failed:\n" + "\n".join(errors))
    logger.info("Config validation passed — %d indicators, %d sources", len(indicators_cfg["indicators"]), len(valid_sources))


def run_pipeline(iso3_filter: Optional[str] = None) -> dict:
    """Run the full ingestion pipeline and return a summary dict.

    Args:
        iso3_filter: if set, only fetch data for that country (useful for testing).
                     None means fetch all countries.
    """
    sources_cfg = load_sources()
    indicators_cfg = load_indicators()

    _validate_config(indicators_cfg, sources_cfg)
    init_db()

    wb_cfg = sources_cfg["sources"]["worldbank"]
    who_cfg = sources_cfg["sources"]["who_gho"]
    owid_cfg = sources_cfg["sources"]["owid"]

    iso3 = iso3_filter if iso3_filter else (None if _FETCH_ALL_COUNTRIES else "IND")

    summary: dict[str, int] = {"worldbank": 0, "who_gho": 0, "owid": 0, "total": 0}
    started_at = datetime.now(timezone.utc).isoformat()

    for ind_id, ind_cfg in indicators_cfg["indicators"].items():
        source = ind_cfg["source"]
        obs: list[Observation] = []

        try:
            if source == "worldbank":
                obs = fetch_worldbank(
                    indicator_id=ind_id,
                    source_code=ind_cfg["source_code"],
                    iso3=iso3,
                    base_url=wb_cfg["base_url"],
                    call_pattern=wb_cfg["call_pattern"],
                    source_name=wb_cfg["display_name"],
                    docs_url=wb_cfg["docs_url"],
                )
            elif source == "who_gho":
                obs = fetch_who(
                    indicator_id=ind_id,
                    source_code=ind_cfg["source_code"],
                    iso3=iso3,
                    base_url=who_cfg["base_url"],
                    call_pattern=who_cfg["call_pattern"],
                    source_name=who_cfg["display_name"],
                    docs_url=who_cfg["docs_url"],
                )
            elif source == "owid":
                obs = fetch_owid(
                    indicator_id=ind_id,
                    source_slug=ind_cfg["source_slug"],
                    iso3=iso3,
                    base_url=owid_cfg["base_url"],
                    call_pattern=owid_cfg["call_pattern"],
                    metadata_pattern=owid_cfg["metadata_pattern"],
                    source_name=owid_cfg["display_name"],
                    docs_url=owid_cfg["docs_url"],
                )
        except Exception as exc:
            logger.error("Pipeline error for indicator '%s': %s", ind_id, exc)
            continue

        written = upsert_observations(obs)
        summary[source] = summary.get(source, 0) + written
        summary["total"] += written
        logger.info("[%s] %s → %d rows written", source, ind_id, written)

    summary["started_at"] = started_at
    summary["finished_at"] = datetime.now(timezone.utc).isoformat()
    logger.info("Pipeline complete: %s", summary)
    return summary
