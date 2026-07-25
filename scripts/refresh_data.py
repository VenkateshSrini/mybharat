"""CLI script to regenerate the data snapshot.

Usage (from project root):
    uv run python -m scripts.refresh_data
    uv run python -m scripts.refresh_data --iso3 IND   # single country (fast smoke test)
"""
import argparse
import json
import logging
import sys
from pathlib import Path

# Ensure project root is on the path when run as __main__
sys.path.insert(0, str(Path(__file__).parent.parent))

from ingestion.pipeline import run_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh the My Bharat data snapshot")
    parser.add_argument(
        "--iso3",
        default=None,
        help="Optional: only fetch data for this ISO3 country code (e.g. IND). "
             "Omit to fetch all countries (default, slower).",
    )
    args = parser.parse_args()

    print(f"Starting data refresh {'for ' + args.iso3 if args.iso3 else '(all countries)'}…")
    summary = run_pipeline(iso3_filter=args.iso3)

    print(f"\nRefresh complete:")
    print(json.dumps(summary, indent=2))
    print(f"\nTotal rows written: {summary['total']}")


if __name__ == "__main__":
    main()
