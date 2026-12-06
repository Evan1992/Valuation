"""The contract every valuation model implements.

A model is a pure function of (snapshot, assumptions). It never fetches data and
never reads config, which keeps it fast to re-run when you move a slider and easy
to test against hand-built spreadsheets.
"""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel

from valuation.data.snapshot import CompanySnapshot
from valuation.engine.result import ValuationResult


class ValuationModel(Protocol):
    name: str
    description: str
    # Pydantic model: field names are the knobs, Field(ge/le) are their bounds.
    assumptions_model: type[BaseModel]

    def derive_defaults(self, snap: CompanySnapshot) -> dict[str, Any]:
        """Company-specific starting values computed from financials (e.g. current margin)."""
        ...

    def check(self, snap: CompanySnapshot) -> list[str]:
        """Warnings about whether this model suits this company."""
        ...

    def value(self, snap: CompanySnapshot, a: BaseModel) -> ValuationResult: ...
