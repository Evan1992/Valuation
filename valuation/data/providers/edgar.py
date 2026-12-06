"""SEC EDGAR fetchers: ticker -> CIK, XBRL company facts, and filing metadata.

SEC requires a descriptive User-Agent with contact info and allows ~10 req/s.
Set it once:  export SEC_USER_AGENT="Your Name your@email.com"
"""

from __future__ import annotations

import os
from typing import Any

from valuation.data.cache import DAY, cached_json
from valuation.data.providers.http import get_text

TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"


class EdgarError(RuntimeError):
    pass


def _headers() -> dict[str, str]:
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        raise EdgarError(
            "SEC requires a User-Agent with contact info. Set it with:\n"
            '  export SEC_USER_AGENT="Your Name your@email.com"'
        )
    return {"User-Agent": ua, "Accept-Encoding": "gzip, deflate"}


def lookup_cik(ticker: str) -> str:
    data = cached_json("edgar:tickers", 7 * DAY, lambda: get_text(TICKER_MAP_URL, _headers()))
    wanted = ticker.upper().replace(".", "-")
    for row in data.values():
        if row["ticker"].upper() == wanted:
            return f"{int(row['cik_str']):010d}"
    raise EdgarError(f"Ticker {ticker!r} not found in SEC ticker list")


def company_facts(cik: str) -> dict[str, Any]:
    return cached_json(f"edgar:facts:{cik}", DAY, lambda: get_text(FACTS_URL.format(cik=cik), _headers()))


def submissions(cik: str) -> dict[str, Any]:
    return cached_json(f"edgar:subs:{cik}", DAY, lambda: get_text(SUBMISSIONS_URL.format(cik=cik), _headers()))
