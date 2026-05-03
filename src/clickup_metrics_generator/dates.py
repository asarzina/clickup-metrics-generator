from __future__ import annotations

from datetime import datetime


def parse_month(value: str) -> tuple[int, int]:
    try:
        parsed = datetime.strptime(value, "%Y-%m")
    except ValueError as exc:
        raise ValueError("Month must use YYYY-MM format, for example 2026-02.") from exc
    return parsed.year, parsed.month
