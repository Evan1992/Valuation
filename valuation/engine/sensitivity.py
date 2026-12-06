"""Two-way sensitivity table: value per share across two assumptions."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel

from valuation.data.snapshot import CompanySnapshot
from valuation.engine.base import ValuationModel


def grid(
    model: ValuationModel,
    snap: CompanySnapshot,
    assumptions: BaseModel,
    row_field: str,
    row_values: Sequence[float],
    col_field: str,
    col_values: Sequence[float],
) -> list[list[float | None]]:
    """None marks invalid combinations (e.g. WACC <= terminal growth)."""
    out: list[list[float | None]] = []
    for r in row_values:
        row: list[float | None] = []
        for c in col_values:
            try:
                a = assumptions.model_copy(update={row_field: r, col_field: c})
                row.append(model.value(snap, a).value_per_share)
            except ValueError:
                row.append(None)
        out.append(row)
    return out
