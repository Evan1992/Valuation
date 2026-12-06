"""Turn raw SEC companyfacts JSON into a CompanySnapshot.

XBRL tags vary between companies and over time, so each line item has an ordered
list of candidate tags. Pure functions only (no network) so this is easy to test.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from valuation.data.sectors import sic_to_sector
from valuation.data.snapshot import AnnualFigure, CompanySnapshot

ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"}
PERIODIC_FORMS = ANNUAL_FORMS | {"10-Q", "10-Q/A"}

FLOW_TAGS: dict[str, list[str]] = {
    "revenue": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
    ],
    "operating_income": ["OperatingIncomeLoss"],
    "pretax_income": [
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    ],
    "income_tax": ["IncomeTaxExpenseBenefit"],
    "interest_expense": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "depreciation": [
        "DepreciationDepletionAndAmortization",
        "DepreciationAndAmortization",
        "DepreciationAmortizationAndAccretionNet",
    ],
}

BALANCE_TAGS: dict[str, list[str]] = {
    "cash": [
        "CashAndCashEquivalentsAtCarryingValue",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
    ],
    "short_term_investments": [
        "ShortTermInvestments",
        "MarketableSecuritiesCurrent",
        "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
    ],
    "book_equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "long_term_debt_total": ["LongTermDebt"],  # includes current portion
    "long_term_debt_noncurrent": ["LongTermDebtNoncurrent"],
    "long_term_debt_current": ["LongTermDebtCurrent"],
    "short_term_borrowings": ["ShortTermBorrowings"],
    "commercial_paper": ["CommercialPaper"],
}


def _rows(facts: dict, tag: str, unit: str = "USD", taxonomy: str = "us-gaap") -> list[dict]:
    return facts.get("facts", {}).get(taxonomy, {}).get(tag, {}).get("units", {}).get(unit, [])


def _is_annual_duration(row: dict) -> bool:
    if "start" not in row:
        return False
    days = (date.fromisoformat(row["end"]) - date.fromisoformat(row["start"])).days
    return 350 <= days <= 380


def annual_series(facts: dict, tags: list[str], unit: str = "USD") -> list[AnnualFigure]:
    """One value per fiscal-year end. Earlier tags win; within a tag the latest filing
    wins (so restated numbers replace originals)."""
    best: dict[str, tuple[int, str, float]] = {}
    for priority, tag in enumerate(tags):
        for r in _rows(facts, tag, unit):
            if r.get("form") not in ANNUAL_FORMS or not _is_annual_duration(r):
                continue
            cur = best.get(r["end"])
            if cur is None or priority < cur[0] or (priority == cur[0] and r["filed"] > cur[1]):
                best[r["end"]] = (priority, r["filed"], float(r["val"]))
    return [AnnualFigure(period_end=date.fromisoformat(end), value=v[2]) for end, v in sorted(best.items())]


def balance_sheet_date(facts: dict) -> date | None:
    ends = [r["end"] for r in _rows(facts, "Assets") if r.get("form") in PERIODIC_FORMS and "start" not in r]
    return date.fromisoformat(max(ends)) if ends else None


def instant_at(facts: dict, tags: list[str], on: date) -> float | None:
    for tag in tags:
        rows = [
            r for r in _rows(facts, tag)
            if r.get("form") in PERIODIC_FORMS and "start" not in r and r["end"] == on.isoformat()
        ]
        if rows:
            return float(max(rows, key=lambda r: r["filed"])["val"])
    return None


def shares_outstanding(facts: dict) -> float | None:
    """Cover-page share count from the most recent filing, summed across share classes."""
    groups: dict[str, tuple[str, float]] = {}
    for r in _rows(facts, "EntityCommonStockSharesOutstanding", unit="shares", taxonomy="dei"):
        filed, total = groups.get(r["accn"], (r["filed"], 0.0))
        groups[r["accn"]] = (filed, total + float(r["val"]))
    if groups:
        return max(groups.values(), key=lambda g: g[0])[1]
    diluted = annual_series(facts, ["WeightedAverageNumberOfDilutedSharesOutstanding"], unit="shares")
    return diluted[-1].value if diluted else None


def snapshot_from_facts(
    ticker: str,
    cik: str | None,
    facts: dict[str, Any],
    submissions: dict[str, Any] | None = None,
    price: float | None = None,
) -> CompanySnapshot:
    warnings: list[str] = []
    submissions = submissions or {}

    series = {k: annual_series(facts, tags) for k, tags in FLOW_TAGS.items()}
    if not series["revenue"]:
        raise ValueError(f"{ticker}: no annual revenue found in XBRL facts")
    fy_end = series["revenue"][-1].period_end

    def latest_flow(key: str) -> float | None:
        matches = [f.value for f in series[key] if f.period_end == fy_end]
        return matches[0] if matches else None

    revenue = series["revenue"][-1].value
    operating_income = latest_flow("operating_income")
    pretax, interest = latest_flow("pretax_income"), latest_flow("interest_expense")
    if operating_income is None:
        if pretax is None:
            raise ValueError(f"{ticker}: no operating income or pretax income for FY ending {fy_end}")
        operating_income = pretax + (interest or 0.0)
        warnings.append("OperatingIncomeLoss not reported; approximated as pretax income + interest expense")

    bs_date = balance_sheet_date(facts) or fy_end

    def bs(key: str) -> float | None:
        return instant_at(facts, BALANCE_TAGS[key], bs_date)

    lt_debt = bs("long_term_debt_total")
    if lt_debt is None:
        lt_debt = (bs("long_term_debt_noncurrent") or 0.0) + (bs("long_term_debt_current") or 0.0)
    total_debt = lt_debt + (bs("short_term_borrowings") or 0.0) + (bs("commercial_paper") or 0.0)
    cash = (bs("cash") or 0.0) + (bs("short_term_investments") or 0.0)
    if bs("cash") is None:
        warnings.append(f"No cash balance found for {bs_date}")
    warnings.append("Debt excludes operating leases")

    shares = shares_outstanding(facts)
    if not shares:
        raise ValueError(f"{ticker}: share count not found")

    sic_raw = submissions.get("sic")
    sic = int(sic_raw) if sic_raw not in (None, "") else None

    return CompanySnapshot(
        ticker=ticker.upper(),
        name=submissions.get("name") or facts.get("entityName") or ticker.upper(),
        cik=cik,
        sic=sic,
        sector=sic_to_sector(sic),
        as_of=bs_date,
        fiscal_year_end=fy_end,
        price=price,
        shares_outstanding=shares,
        revenue=revenue,
        operating_income=operating_income,
        pretax_income=pretax,
        income_tax=latest_flow("income_tax"),
        interest_expense=interest,
        capex=latest_flow("capex"),
        depreciation=latest_flow("depreciation"),
        total_debt=total_debt,
        cash=cash,
        book_equity=bs("book_equity"),
        revenue_history=series["revenue"],
        operating_income_history=series["operating_income"],
        data_warnings=warnings,
    )
