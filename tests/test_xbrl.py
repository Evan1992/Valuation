from datetime import date

import pytest

from valuation.data import xbrl
from valuation.data.sectors import sic_to_sector


def fact(val, end, start=None, form="10-K", filed="2025-02-01", accn="a1"):
    row = {"val": val, "end": end, "form": form, "filed": filed, "accn": accn}
    if start:
        row["start"] = start
    return row


def usd(*rows):
    return {"units": {"USD": list(rows)}}


FACTS = {
    "entityName": "Synthetic Inc",
    "facts": {
        "dei": {
            "EntityCommonStockSharesOutstanding": {"units": {"shares": [
                fact(90, "2024-01-20", accn="old", filed="2024-02-01"),
                fact(70, "2025-01-20", accn="new", filed="2025-02-01"),  # class A
                fact(30, "2025-01-20", accn="new", filed="2025-02-01"),  # class B
            ]}},
        },
        "us-gaap": {
            # Old tag for history, new tag for recent years
            "SalesRevenueNet": usd(fact(800, "2022-12-31", "2022-01-01", filed="2023-02-01")),
            "RevenueFromContractWithCustomerExcludingAssessedTax": usd(
                fact(900, "2023-12-31", "2023-01-01", filed="2024-02-01"),
                fact(910, "2023-12-31", "2023-01-01", filed="2025-02-01"),  # restated
                fact(1000, "2024-12-31", "2024-01-01"),
                fact(260, "2024-12-31", "2024-10-01", form="10-Q"),        # quarterly: ignored
            ),
            "OperatingIncomeLoss": usd(fact(150, "2024-12-31", "2024-01-01")),
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest":
                usd(fact(140, "2024-12-31", "2024-01-01")),
            "IncomeTaxExpenseBenefit": usd(fact(28, "2024-12-31", "2024-01-01")),
            "Assets": usd(fact(5000, "2024-12-31"), fact(5200, "2025-03-31", form="10-Q", filed="2025-05-01")),
            "CashAndCashEquivalentsAtCarryingValue": usd(
                fact(300, "2024-12-31"), fact(320, "2025-03-31", form="10-Q", filed="2025-05-01")),
            "ShortTermInvestments": usd(fact(50, "2025-03-31", form="10-Q", filed="2025-05-01")),
            "LongTermDebtNoncurrent": usd(fact(400, "2025-03-31", form="10-Q", filed="2025-05-01")),
            "LongTermDebtCurrent": usd(fact(40, "2025-03-31", form="10-Q", filed="2025-05-01")),
            "CommercialPaper": usd(fact(10, "2025-03-31", form="10-Q", filed="2025-05-01")),
        },
    },
}


def test_snapshot_from_facts():
    s = xbrl.snapshot_from_facts("syn", "0000000001", FACTS, {"name": "Synthetic Inc", "sic": "7372"}, price=12.0)
    assert s.ticker == "SYN" and s.sector == "software"
    assert s.revenue == 1000 and s.fiscal_year_end == date(2024, 12, 31)
    assert [f.value for f in s.revenue_history] == [800, 910, 1000]  # tag fallback + restatement
    assert s.operating_income == 150
    assert s.effective_tax_rate == pytest.approx(0.2)
    assert s.as_of == date(2025, 3, 31)                               # latest balance sheet (10-Q)
    assert s.cash == 370
    assert s.total_debt == 450
    assert s.shares_outstanding == 100                                # latest filing, classes summed


def test_operating_income_fallback():
    facts = {"facts": {"us-gaap": {k: v for k, v in FACTS["facts"]["us-gaap"].items() if k != "OperatingIncomeLoss"}
                       | {"InterestExpense": usd(fact(5, "2024-12-31", "2024-01-01"))},
                       "dei": FACTS["facts"]["dei"]}}
    s = xbrl.snapshot_from_facts("syn", None, facts)
    assert s.operating_income == 145
    assert any("approximated" in w for w in s.data_warnings)


@pytest.mark.parametrize("sic,sector", [(3674, "semiconductors"), (7372, "software"), (6021, "financials"),
                                        (6798, "real_estate"), (2834, "healthcare"), (None, "default")])
def test_sic_mapping(sic, sector):
    assert sic_to_sector(sic) == sector
