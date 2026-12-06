"""Reverse DCF: find the assumption value at which model value == market price.

Answers "what is the market pricing in?" e.g. the revenue growth implied by today's price.
"""

from __future__ import annotations

from pydantic import BaseModel

from valuation.data.snapshot import CompanySnapshot
from valuation.engine.base import ValuationModel

DEFAULT_BOUNDS: dict[str, tuple[float, float]] = {
    "revenue_growth": (-0.30, 1.00),
    "target_operating_margin": (-0.30, 0.80),
    "terminal_growth": (-0.03, 0.06),
    "wacc_override": (0.03, 0.25),
    "sales_to_capital": (0.1, 10.0),
}


def solve_for(
    model: ValuationModel,
    snap: CompanySnapshot,
    assumptions: BaseModel,
    field: str,
    target_per_share: float,
    bounds: tuple[float, float] | None = None,
    tol: float = 1e-6,
    max_iter: int = 200,
) -> float:
    if field not in type(assumptions).model_fields:
        raise KeyError(f"{field!r} is not an assumption of {model.name}")
    lo, hi = bounds or DEFAULT_BOUNDS.get(field) or (-1.0, 1.0)

    def gap(x: float) -> float:
        return model.value(snap, assumptions.model_copy(update={field: x})).value_per_share - target_per_share

    g_lo, g_hi = gap(lo), gap(hi)
    if g_lo * g_hi > 0:
        raise ValueError(
            f"No solution for {field} in [{lo}, {hi}]: value ranges from "
            f"{g_lo + target_per_share:,.2f} to {g_hi + target_per_share:,.2f} vs target {target_per_share:,.2f}"
        )
    for _ in range(max_iter):
        mid = (lo + hi) / 2
        g_mid = gap(mid)
        if abs(g_mid) < tol or hi - lo < tol:
            return mid
        if g_lo * g_mid < 0:
            hi = mid
        else:
            lo, g_lo = mid, g_mid
    return (lo + hi) / 2
