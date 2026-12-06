"""Latest share price. Uses yfinance (unofficial) if installed: `uv sync --extra prices`.

Swap this module for a paid source (FMP, Polygon, Tiingo) when reliability matters.
"""

from __future__ import annotations

from valuation.data.cache import cached_text


class PriceUnavailable(RuntimeError):
    pass


def _fetch(ticker: str) -> str:
    try:
        import yfinance as yf
    except ImportError as e:
        raise PriceUnavailable("yfinance not installed (uv sync --extra prices), or pass --price") from e
    hist = yf.Ticker(ticker).history(period="5d")
    if hist.empty:
        raise PriceUnavailable(f"No recent price for {ticker}")
    return str(float(hist["Close"].iloc[-1]))


def latest_price(ticker: str) -> float:
    return float(cached_text(f"price:{ticker.upper()}", 6 * 3600, lambda: _fetch(ticker)))
