"""WHO Global Health Observatory (GHO) OData API fetcher.

Reads connection details from sources.hocon (passed as arguments) — no
hardcoded URLs in this module.

Layering: may import from common/ and data/db.py only.
"""
import logging
from datetime import datetime, timezone
from typing import Optional

import httpx

from data.db import Observation

logger = logging.getLogger(__name__)

_TIMEOUT = 30.0


def fetch_who(
    indicator_id: str,
    source_code: str,
    iso3: Optional[str],
    base_url: str,
    call_pattern: str,
    source_name: str,
    docs_url: str,
) -> list[Observation]:
    """Fetch observations from the WHO GHO OData API.

    Args:
        indicator_id: internal indicator key (e.g. 'life_expectancy_who')
        source_code:  GHO indicator code (e.g. 'WHOSIS_000001')
        iso3:         ISO-3166-1 alpha-3 country code, or None for all countries
        base_url:     from sources.hocon sources.who_gho.base_url
        call_pattern: from sources.hocon sources.who_gho.call_pattern
        source_name:  human-readable source label for provenance
        docs_url:     docs link stored as source_url on every observation
    """
    if iso3:
        url = call_pattern.format(base_url=base_url, code=source_code, iso3=iso3)
    else:
        url = f"{base_url}/{source_code}"

    retrieved_at = datetime.now(timezone.utc).isoformat()
    observations: list[Observation] = []

    try:
        next_url: Optional[str] = url
        while next_url:
            logger.debug("WHO fetch: %s", next_url)
            resp = httpx.get(next_url, timeout=_TIMEOUT)
            resp.raise_for_status()
            payload = resp.json()

            records: list[dict] = payload.get("value", [])
            for rec in records:
                numeric_val = rec.get("NumericValue")
                if numeric_val is None:
                    continue
                spatial = rec.get("SpatialDim", "")
                if not spatial or len(spatial) != 3:
                    continue
                time_dim = rec.get("TimeDim")
                if time_dim is None:
                    continue
                try:
                    year = int(time_dim)
                    value = float(numeric_val)
                except (ValueError, TypeError):
                    continue

                obs_url = f"{base_url}/{source_code}?$filter=SpatialDim eq '{spatial}'"
                observations.append(
                    Observation(
                        indicator_id=indicator_id,
                        country_iso3=spatial.upper(),
                        year=year,
                        value=value,
                        source_name=source_name,
                        source_url=obs_url,
                        source_last_updated=None,
                        retrieved_at=retrieved_at,
                    )
                )

            next_url = payload.get("@odata.nextLink")

    except httpx.HTTPStatusError as exc:
        logger.error("WHO HTTP error for %s/%s: %s", source_code, iso3, exc)
    except Exception as exc:
        logger.error("WHO unexpected error for %s/%s: %s", source_code, iso3, exc)

    logger.info("WHO %s/%s → %d observations", source_code, iso3 or "all", len(observations))
    return observations


if __name__ == "__main__":
    from common.hocon_config import load_sources

    logging.basicConfig(level=logging.INFO)
    sources = load_sources()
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
    print(f"Fetched {len(rows)} rows for IND life_expectancy_who")
    for r in rows[:3]:
        print(r)
