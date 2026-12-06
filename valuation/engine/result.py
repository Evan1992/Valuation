from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class ValuationResult(BaseModel):
    ticker: str
    model: str
    as_of: date
    value_per_share: float
    price: float | None = None

    enterprise_value: float
    equity_value: float
    pv_forecast: float
    pv_terminal: float
    discount_rate: dict[str, Any] = Field(default_factory=dict)

    assumptions: dict[str, Any] = Field(default_factory=dict)
    provenance: dict[str, str] = Field(default_factory=dict)
    projections: list[dict[str, float]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @property
    def terminal_share(self) -> float:
        return self.pv_terminal / self.enterprise_value if self.enterprise_value else 0.0

    @property
    def upside(self) -> float | None:
        return self.value_per_share / self.price - 1 if self.price else None

    @property
    def margin_of_safety(self) -> float | None:
        """(value - price) / value. Positive = trading below estimated value."""
        if not self.price or self.value_per_share <= 0:
            return None
        return (self.value_per_share - self.price) / self.value_per_share
