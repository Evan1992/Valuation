from datetime import date

import pytest

from valuation.data.snapshot import AnnualFigure, CompanySnapshot


@pytest.fixture
def snap() -> CompanySnapshot:
    return CompanySnapshot(
        ticker="TEST",
        name="Test Corp",
        sector="industrials",
        as_of=date(2025, 12, 31),
        fiscal_year_end=date(2025, 12, 31),
        price=100.0,
        shares_outstanding=13.0,
        revenue=1000.0,
        operating_income=200.0,
        pretax_income=190.0,
        income_tax=38.0,
        total_debt=200.0,
        cash=100.0,
        revenue_history=[
            AnnualFigure(period_end=date(y, 12, 31), value=v)
            for y, v in [(2022, 751.3148), (2023, 826.4463), (2024, 909.0909), (2025, 1000.0)]
        ],
    )
