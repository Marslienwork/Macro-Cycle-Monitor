"""Yahoo fetcher tests with a fixed in-memory history frame (no network)."""

import numpy as np
import pandas as pd
import pytest

from macro_cycle.fetchers import yahoo
from macro_cycle.schema import COLUMNS, FetchError

FETCHED_AT = "2026-12-09T06:00:00+00:00"


def fake_history():
    idx = pd.DatetimeIndex(
        ["2026-12-04 00:00", "2026-12-07 00:00", "2026-12-08 00:00"], name="Date"
    ).tz_localize("America/Chicago")
    return pd.DataFrame(
        {
            "Open": [20.0, 22.2, 22.4],
            "High": [21.0, 24.7, 23.7],
            "Low": [19.5, 21.3, 21.4],
            "Close": [20.5, np.nan, 21.83],
            "Adj Close": [20.5, np.nan, 21.83],
            "Volume": [0, 0, 0],
        },
        index=idx,
    )


def test_parse_history_uses_local_trading_date_and_close():
    df = yahoo.parse_history(fake_history(), "^VIX", FETCHED_AT)
    assert list(df.columns) == COLUMNS
    assert list(df["period"].dt.strftime("%Y-%m-%d")) == ["2026-12-04", "2026-12-07", "2026-12-08"]
    assert df["value"].iloc[2] == pytest.approx(21.83)
    assert pd.isna(df["value"].iloc[1])  # not filled
    assert df["release_date"].isna().all()
    assert (df["source"] == "YAHOO").all() and (df["series_id"] == "^VIX").all()


def test_empty_history_raises():
    empty = fake_history().iloc[0:0]
    with pytest.raises(FetchError, match="empty history"):
        yahoo.parse_history(empty, "NOPE", FETCHED_AT)


def test_fetch_ticker_wraps_exceptions():
    def boom(ticker):
        raise ValueError("rate limited")

    with pytest.raises(FetchError, match="ValueError: rate limited"):
        yahoo.fetch_ticker("^VIX", FETCHED_AT, history_fn=boom)


def test_fetch_ticker_with_injected_history():
    df = yahoo.fetch_ticker("^VIX", FETCHED_AT, history_fn=lambda t: fake_history())
    assert len(df) == 3
