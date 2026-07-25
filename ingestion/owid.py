"""Our World in Data (OWID) Grapher CSV API fetcher.

Reads connection details from sources.hocon (passed as arguments) — no
hardcoded URLs in this module.  Fetches the .metadata.json endpoint to
populate source_name / source_url automatically.

Layering: may import from common/ and data/db.py only.
"""
import io
import logging
from datetime import datetime, timezone
from typing import Optional

import httpx
import pandas as pd

from data.db import Observation

logger = logging.getLogger(__name__)

_TIMEOUT = 45.0


def _fetch_metadata(metadata_url: str) -> dict:
    """Return citation dict from the OWID metadata endpoint, or {} on error."""
    try:
        resp = httpx.get(metadata_url, timeout=_TIMEOUT, follow_redirects=True)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        logger.warning("OWID metadata fetch failed (%s): %s", metadata_url, exc)
        return {}


def fetch_owid(
    indicator_id: str,
    source_slug: str,
    iso3: Optional[str],
    base_url: str,
    call_pattern: str,
    metadata_pattern: str,
    source_name: str,
    docs_url: str,
) -> list[Observation]:
    """Fetch observations from the OWID Grapher CSV API.

    Args:
        indicator_id:     internal indicator key (e.g. 'hdi')
        source_slug:      OWID chart slug (e.g. 'human-development-index')
        iso3:             ISO-3166-1 alpha-3 code to filter, or None for all
        base_url:         from sources.hocon sources.owid.base_url
        call_pattern:     from sources.hocon sources.owid.call_pattern
        metadata_pattern: from sources.hocon sources.owid.metadata_pattern
        source_name:      fallback human-readable source label
        docs_url:         fallback docs link
    """
    csv_url = call_pattern.format(base_url=base_url, slug=source_slug)
    meta_url = metadata_pattern.format(base_url=base_url, slug=source_slug)

    retrieved_at = datetime.now(timezone.utc).isoformat()
    observations: list[Observation] = []

    # --- fetch citation metadata first (best-effort) ---
    meta = _fetch_metadata(meta_url)
    citation = meta.get("chart", {})
    resolved_source_name = (
        citation.get("citationShort")
        or meta.get("origins", [{}])[0].get("producer")
        or source_name
    )
    source_last_updated: Optional[str] = (
        citation.get("updatedAt")
        or meta.get("origins", [{}])[0].get("datePublished")
    )

    # --- fetch CSV ---
    try:
        logger.debug("OWID CSV fetch: %s", csv_url)
        resp = httpx.get(csv_url, timeout=_TIMEOUT, follow_redirects=True)
        resp.raise_for_status()
        df = pd.read_csv(io.StringIO(resp.text))
    except httpx.HTTPStatusError as exc:
        logger.error("OWID HTTP error for slug '%s': %s", source_slug, exc)
        return observations
    except Exception as exc:
        logger.error("OWID unexpected error for slug '%s': %s", source_slug, exc)
        return observations

    # --- normalise column names ---
    df.columns = [c.strip() for c in df.columns]

    # OWID CSVs always have Entity, Code, Year as first 3 columns; value is the 4th+
    required = {"Entity", "Code", "Year"}
    if not required.issubset(set(df.columns)):
        logger.error("OWID CSV for '%s' missing expected columns: %s", source_slug, df.columns.tolist())
        return observations

    value_cols = [c for c in df.columns if c not in required]
    if not value_cols:
        logger.error("OWID CSV for '%s' has no value column", source_slug)
        return observations
    value_col = value_cols[0]

    # --- filter by country if requested ---
    if iso3:
        df = df[df["Code"].str.upper() == iso3.upper()]

    for _, row in df.iterrows():
        code = str(row.get("Code", "")).strip().upper()
        if not code or len(code) != 3 or code == "NAN":
            continue
        try:
            year = int(row["Year"])
            raw_val = row[value_col]
            if pd.isna(raw_val):
                continue
            value = float(raw_val)
        except (ValueError, TypeError):
            continue

        observations.append(
            Observation(
                indicator_id=indicator_id,
                country_iso3=code,
                year=year,
                value=value,
                source_name=resolved_source_name,
                source_url=csv_url,
                source_last_updated=source_last_updated,
                retrieved_at=retrieved_at,
            )
        )

    logger.info("OWID %s/%s → %d observations", source_slug, iso3 or "all", len(observations))
    return observations


if __name__ == "__main__":
    from common.hocon_config import load_sources

    logging.basicConfig(level=logging.INFO)
    sources = load_sources()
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
    print(f"Fetched {len(rows)} rows for IND hdi")
    for r in rows[:3]:
        print(r)
