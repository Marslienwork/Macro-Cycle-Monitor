"""Yahoo Finance fetcher (via yfinance).

- `value` is the daily Close (auto_adjust=False: split-adjusted, not dividend-adjusted).
- `period` is the trading date in the exchange's local time zone.
- yfinance returns an empty frame (not an exception) for unknown or failed tickers; that is
  raised here as a FetchError.
- The latest row can be an intraday (not yet settled) bar when fetched during trading hours.
- No release date is available, so `release_date` is NaT.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from macro_cycle.schema import FetchError, make_frame

SOURCE = "YAHOO"


def default_history(ticker: str) -> pd.DataFrame:
    import yfinance as yf

    return yf.Ticker(ticker).history(period="max", auto_adjust=False, actions=False)


def parse_history(hist: pd.DataFrame, ticker: str, fetched_at: str) -> pd.DataFrame:
    if hist is None or hist.empty:
        raise FetchError(SOURCE, ticker, "empty history returned (unknown ticker or download failure)")
    if "Close" not in hist.columns:
        raise FetchError(SOURCE, ticker, f"no 'Close' column in history: {list(hist.columns)}")
    idx = pd.DatetimeIndex(hist.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    period = idx.normalize()
    if period.duplicated().any():
        raise FetchError(SOURCE, ticker, "duplicate trading dates in history")
    return make_frame(ticker, SOURCE, period, hist["Close"].to_numpy(), None, fetched_at)


def fetch_ticker(
    ticker: str,
    fetched_at: str,
    history_fn: Callable[[str], pd.DataFrame] = default_history,
) -> pd.DataFrame:
    try:
        hist = history_fn(ticker)
    except Exception as exc:  # yfinance raises a variety of exception types
        raise FetchError(SOURCE, ticker, f"{type(exc).__name__}: {exc}") from None
    return parse_history(hist, ticker, fetched_at)
