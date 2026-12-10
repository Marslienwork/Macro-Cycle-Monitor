"""Yahoo Finance fetcher (via yfinance).

- History is requested with auto_adjust=False so both price columns are available:
  "Close" (split-adjusted, not dividend-adjusted) and "Adj Close" (split- and
  dividend-adjusted). Each series spec names which one is stored as `value`.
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
PRICE_FIELDS = ("Close", "Adj Close")


def default_history(ticker: str) -> pd.DataFrame:
    import yfinance as yf

    return yf.Ticker(ticker).history(period="max", auto_adjust=False, actions=False)


def parse_history(hist: pd.DataFrame, series_id: str, fetched_at: str, price_field: str = "Close") -> pd.DataFrame:
    if price_field not in PRICE_FIELDS:
        raise ValueError(f"price_field must be one of {PRICE_FIELDS}, got {price_field!r}")
    if hist is None or hist.empty:
        raise FetchError(SOURCE, series_id, "empty history returned (unknown ticker or download failure)")
    if price_field not in hist.columns:
        raise FetchError(SOURCE, series_id, f"no '{price_field}' column in history: {list(hist.columns)}")
    idx = pd.DatetimeIndex(hist.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    period = idx.normalize()
    if period.duplicated().any():
        raise FetchError(SOURCE, series_id, "duplicate trading dates in history")
    return make_frame(series_id, SOURCE, period, hist[price_field].to_numpy(), None, fetched_at)


def fetch_history(series_id: str, ticker: str, history_fn: Callable[[str], pd.DataFrame] = default_history) -> pd.DataFrame:
    """The table as downloaded (used for parsing and for the raw-content archive)."""
    try:
        return history_fn(ticker)
    except Exception as exc:  # yfinance raises a variety of exception types
        raise FetchError(SOURCE, series_id, f"{type(exc).__name__}: {exc}") from None


def history_to_csv_bytes(hist: pd.DataFrame) -> bytes:
    """Stand-in for a raw file: the downloaded table, all columns, as CSV."""
    return hist.to_csv(lineterminator="\n").encode("utf-8")


def fetch_series(
    series_id: str,
    ticker: str,
    price_field: str,
    fetched_at: str,
    history_fn: Callable[[str], pd.DataFrame] = default_history,
) -> pd.DataFrame:
    return parse_history(fetch_history(series_id, ticker, history_fn), series_id, fetched_at, price_field)
