"""World Bank Indicators API v2 fetcher.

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

_TIMEOUT = 60.0
_MRV = 15  # most-recent N years to fetch per indicator


def fetch_worldbank(
    indicator_id: str,
    source_code: str,
    iso3: Optional[str],
    base_url: str,
    call_pattern: str,
    source_name: str,
    docs_url: str,
) -> list[Observation]:
    """Fetch observations from the World Bank Indicators API.

    Args:
        indicator_id: internal indicator key (e.g. 'gdp_growth')
        source_code:  WDI code (e.g. 'NY.GDP.MKTP.KD.ZG')
        iso3:         ISO-3166-1 alpha-3 country code, or None for all countries
        base_url:     from sources.hocon sources.worldbank.base_url
        call_pattern: from sources.hocon sources.worldbank.call_pattern
        source_name:  human-readable source label for provenance
        docs_url:     docs link stored as source_url on every observation
    """
    country = iso3 if iso3 else "all"
    base_obs_url = (
        f"https://api.worldbank.org/v2/country/{country}/indicator/{source_code}?format=json"
    )
    url = call_pattern.format(base_url=base_url, iso3=country, code=source_code)
    url = f"{url}&mrv={_MRV}"

    retrieved_at = datetime.now(timezone.utc).isoformat()
    observations: list[Observation] = []
    page = 1

    try:
        while True:
            paged_url = f"{url}&page={page}"
            logger.debug("WB fetch: %s", paged_url)
            resp = httpx.get(paged_url, timeout=_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()

            if not isinstance(data, list) or len(data) < 2 or not data[1]:
                break

            meta: dict = data[0]
            records: list[dict] = data[1]

            for rec in records:
                if rec.get("value") is None:
                    continue
                try:
                    year = int(rec["date"])
                    value = float(rec["value"])
                    iso3_code: str = rec.get("countryiso3code", "")
                    if not iso3_code or len(iso3_code) != 3:
                        continue
                    obs_url = (
                        f"https://api.worldbank.org/v2/country/{iso3_code}"
                        f"/indicator/{source_code}?format=json"
                    )
                    observations.append(
                        Observation(
                            indicator_id=indicator_id,
                            country_iso3=iso3_code.upper(),
                            year=year,
                            value=value,
                            source_name=source_name,
                            source_url=obs_url,
                            source_last_updated=None,
                            retrieved_at=retrieved_at,
                        )
                    )
                except (ValueError, KeyError, TypeError):
                    continue

            current_page = int(meta.get("page", page))
            total_pages = int(meta.get("pages", 1))
            if current_page >= total_pages:
                break
            page += 1

    except httpx.HTTPStatusError as exc:
        logger.error("WB HTTP error for %s/%s: %s", source_code, country, exc)
    except Exception as exc:
        logger.error("WB unexpected error for %s/%s: %s", source_code, country, exc)

    logger.info("WB %s/%s → %d observations", source_code, country, len(observations))
    return observations


if __name__ == "__main__":
    import json
    from common.hocon_config import load_sources

    logging.basicConfig(level=logging.INFO)
    sources = load_sources()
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
    print(f"Fetched {len(rows)} rows for IND gdp_growth")
    for r in rows[:3]:
        print(r)
