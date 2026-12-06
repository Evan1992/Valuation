"""Build a CompanySnapshot for a ticker from live sources (cached)."""

from __future__ import annotations

from valuation.data import xbrl
from valuation.data.providers import edgar, prices
from valuation.data.snapshot import CompanySnapshot


def build_snapshot(ticker: str, price: float | None = None) -> CompanySnapshot:
    cik = edgar.lookup_cik(ticker)
    snap = xbrl.snapshot_from_facts(ticker, cik, edgar.company_facts(cik), edgar.submissions(cik), price=price)
    if snap.price is None:
        try:
            snap.price = prices.latest_price(ticker)
        except prices.PriceUnavailable as e:
            snap.data_warnings.append(f"No market price: {e}")
    return snap
