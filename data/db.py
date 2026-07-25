"""SQLite schema, Observation dataclass, and read/write helpers.

Layering rule: this module may only import from common/.
No imports from ingestion/, api/, or ui/.
"""
import sqlite3
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent / "snapshot" / "my_bharat.db"

_DDL = """
CREATE TABLE IF NOT EXISTS observations (
    indicator_id        TEXT NOT NULL,
    country_iso3        TEXT NOT NULL,
    year                INTEGER NOT NULL,
    value               REAL,
    source_name         TEXT NOT NULL,
    source_url          TEXT NOT NULL,
    source_last_updated TEXT,
    retrieved_at        TEXT NOT NULL,
    PRIMARY KEY (indicator_id, country_iso3, year)
);
CREATE INDEX IF NOT EXISTS idx_obs_indicator ON observations(indicator_id);
CREATE INDEX IF NOT EXISTS idx_obs_country   ON observations(country_iso3);
"""


@dataclass
class Observation:
    indicator_id: str
    country_iso3: str
    year: int
    value: Optional[float]
    source_name: str
    source_url: str
    source_last_updated: Optional[str]
    retrieved_at: str


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.executescript(_DDL)
    logger.info("Database initialised at %s", db_path)


def upsert_observations(observations: list[Observation], db_path: Path = DB_PATH) -> int:
    """Insert or replace observations; returns count written."""
    if not observations:
        return 0
    sql = """
        INSERT OR REPLACE INTO observations
            (indicator_id, country_iso3, year, value,
             source_name, source_url, source_last_updated, retrieved_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    rows = [
        (o.indicator_id, o.country_iso3, o.year, o.value,
         o.source_name, o.source_url, o.source_last_updated, o.retrieved_at)
        for o in observations
    ]
    with get_connection(db_path) as conn:
        conn.executemany(sql, rows)
    return len(rows)


def get_latest_for_country(iso3: str, db_path: Path = DB_PATH) -> list[sqlite3.Row]:
    """Latest value for every indicator for a given country."""
    sql = """
        SELECT o.*
        FROM observations o
        INNER JOIN (
            SELECT indicator_id, MAX(year) AS max_year
            FROM observations
            WHERE country_iso3 = ?
            GROUP BY indicator_id
        ) latest ON o.indicator_id = latest.indicator_id
                 AND o.year = latest.max_year
                 AND o.country_iso3 = ?
    """
    with get_connection(db_path) as conn:
        return conn.execute(sql, (iso3, iso3)).fetchall()


def get_history(indicator_id: str, iso3: str, db_path: Path = DB_PATH) -> list[sqlite3.Row]:
    """Full time series for one indicator/country, ordered by year."""
    sql = """
        SELECT * FROM observations
        WHERE indicator_id = ? AND country_iso3 = ?
        ORDER BY year ASC
    """
    with get_connection(db_path) as conn:
        return conn.execute(sql, (indicator_id, iso3)).fetchall()


def get_latest_for_indicator(indicator_id: str, db_path: Path = DB_PATH) -> list[sqlite3.Row]:
    """Latest value for all countries for one indicator (for comparison/map)."""
    sql = """
        SELECT o.*
        FROM observations o
        INNER JOIN (
            SELECT country_iso3, MAX(year) AS max_year
            FROM observations
            WHERE indicator_id = ?
            GROUP BY country_iso3
        ) latest ON o.country_iso3 = latest.country_iso3
                 AND o.year = latest.max_year
                 AND o.indicator_id = ?
    """
    with get_connection(db_path) as conn:
        return conn.execute(sql, (indicator_id, indicator_id)).fetchall()


def get_latest_for_category(category: str, iso3: str, db_path: Path = DB_PATH) -> list[sqlite3.Row]:
    """Latest values for all indicators in a category for a given country.
    Requires caller to supply matching indicator_ids for that category."""
    sql = """
        SELECT o.*
        FROM observations o
        INNER JOIN (
            SELECT indicator_id, MAX(year) AS max_year
            FROM observations
            WHERE country_iso3 = ? AND indicator_id IN (
                SELECT DISTINCT indicator_id FROM observations WHERE country_iso3 = ?
            )
            GROUP BY indicator_id
        ) latest ON o.indicator_id = latest.indicator_id
                 AND o.year = latest.max_year
                 AND o.country_iso3 = ?
    """
    with get_connection(db_path) as conn:
        return conn.execute(sql, (iso3, iso3, iso3)).fetchall()


def get_sources(db_path: Path = DB_PATH) -> list[sqlite3.Row]:
    """Distinct list of every source used (name + url)."""
    sql = """
        SELECT DISTINCT source_name, source_url
        FROM observations
        ORDER BY source_name
    """
    with get_connection(db_path) as conn:
        return conn.execute(sql).fetchall()


def get_all_indicator_ids(db_path: Path = DB_PATH) -> list[str]:
    sql = "SELECT DISTINCT indicator_id FROM observations ORDER BY indicator_id"
    with get_connection(db_path) as conn:
        return [row[0] for row in conn.execute(sql).fetchall()]
