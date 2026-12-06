"""Normalized, point-in-time view of a company that every valuation model consumes."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class AnnualFigure(BaseModel):
    period_end: date
    value: float

    @property
    def fiscal_year(self) -> int:
        return self.period_end.year


class CompanySnapshot(BaseModel):
    """All money values are in absolute USD (not thousands or millions).

    Income-statement items come from the latest full fiscal year; balance-sheet
    items come from the latest filed balance sheet (10-K or 10-Q), dated `as_of`.
    """

    ticker: str
    name: str
    cik: str | None = None
    sic: int | None = None
    sector: str = "default"
    as_of: date = Field(description="Balance sheet date")
    fiscal_year_end: date | None = Field(None, description="End of the fiscal year used for income items")

    price: float | None = None
    shares_outstanding: float = Field(gt=0)

    revenue: float
    operating_income: float
    pretax_income: float | None = None
    income_tax: float | None = None
    interest_expense: float | None = None
    capex: float | None = None
    depreciation: float | None = None

    total_debt: float = 0.0
    cash: float = Field(0.0, description="Cash, equivalents and short-term investments")
    book_equity: float | None = None

    revenue_history: list[AnnualFigure] = Field(default_factory=list)
    operating_income_history: list[AnnualFigure] = Field(default_factory=list)
    data_warnings: list[str] = Field(default_factory=list)

    @property
    def operating_margin(self) -> float:
        return self.operating_income / self.revenue if self.revenue else 0.0

    @property
    def effective_tax_rate(self) -> float | None:
        if self.pretax_income and self.pretax_income > 0 and self.income_tax is not None:
            return min(max(self.income_tax / self.pretax_income, 0.0), 0.5)
        return None

    @property
    def market_cap(self) -> float | None:
        return self.price * self.shares_outstanding if self.price else None

    def revenue_cagr(self, years: int = 3) -> float | None:
        """Compound annual revenue growth over the last `years` fiscal years."""
        hist = self.revenue_history
        if len(hist) < years + 1:
            return None
        first, last = hist[-(years + 1)], hist[-1]
        if last.fiscal_year - first.fiscal_year != years or first.value <= 0 or last.value <= 0:
            return None
        return (last.value / first.value) ** (1 / years) - 1
