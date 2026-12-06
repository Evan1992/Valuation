"""FRED macro series via the public CSV endpoint (no API key needed)."""

from __future__ import annotations

import csv
import io
from datetime import date

from valuation.data.cache import DAY, cached_text
from valuation.data.providers.http import get_text

CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"


def latest(series_id: str) -> tuple[date, float]:
    """Latest non-missing observation of a FRED series."""
    text = cached_text(f"fred:{series_id}", DAY / 2, lambda: get_text(CSV_URL.format(series=series_id)))
    rows = list(csv.reader(io.StringIO(text)))[1:]
    for day, value in reversed(rows):
        try:
            return date.fromisoformat(day), float(value)
        except ValueError:
            continue  # FRED marks missing days with "." or ""
    raise ValueError(f"No observations for FRED series {series_id}")


def ten_year_treasury() -> float:
    """10-year Treasury constant-maturity yield as a decimal (4.2% -> 0.042)."""
    return latest("DGS10")[1] / 100
