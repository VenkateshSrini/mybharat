"""Shared number and date formatting helpers used by api and ui layers."""
from typing import Optional


def format_number(value: Optional[float], unit: str = "", precision: int = 2) -> str:
    """Return a human-readable string for a numeric indicator value."""
    if value is None:
        return "N/A"
    if abs(value) >= 1_000_000_000_000:
        return f"{value / 1_000_000_000_000:.{precision}f} T {unit}".strip()
    if abs(value) >= 1_000_000_000:
        return f"{value / 1_000_000_000:.{precision}f} B {unit}".strip()
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:.{precision}f} M {unit}".strip()
    return f"{value:,.{precision}f} {unit}".strip()


def format_pct(value: Optional[float], precision: int = 1) -> str:
    if value is None:
        return "N/A"
    return f"{value:.{precision}f}%"


def format_year(year: Optional[int]) -> str:
    if year is None:
        return "N/A"
    return str(year)


def trend_arrow(current: Optional[float], previous: Optional[float], higher_is_better: Optional[bool]) -> str:
    """Return a directional arrow and colour class based on trend direction vs. desirability."""
    if current is None or previous is None:
        return "➡️"
    delta = current - previous
    if abs(delta) < 1e-9:
        return "➡️"
    going_up = delta > 0
    if higher_is_better is None:
        return "↑" if going_up else "↓"
    if going_up:
        return "🟢 ↑" if higher_is_better else "🔴 ↑"
    return "🔴 ↓" if higher_is_better else "🟢 ↓"
