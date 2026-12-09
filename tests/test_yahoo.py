"""Yahoo fetcher tests with a fixed in-memory history frame (no network)."""

import numpy as np
import pandas as pd
import pytest

from macro_cycle.fetchers import yahoo
from macro_cycle.schema import COLUMNS, FetchError
from macro_cycle.series_specs import ALL_SPECS, specs_for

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
            "Adj Close": [19.9, np.nan, 21.83],
            "Volume": [0, 0, 0],
        },
        index=idx,
    )


def test_parse_history_uses_local_trading_date_and_close():
    df = yahoo.parse_history(fake_history(), "^VIX", FETCHED_AT)
    assert list(df.columns) == COLUMNS
    assert list(df["period"].dt.strftime("%Y-%m-%d")) == ["2026-12-04", "2026-12-07", "2026-12-08"]
    assert df["value"].iloc[0] == pytest.approx(20.5)
    assert df["value"].iloc[2] == pytest.approx(21.83)
    assert pd.isna(df["value"].iloc[1])  # not filled
    assert df["release_date"].isna().all()
    assert (df["source"] == "YAHOO").all() and (df["series_id"] == "^VIX").all()


def test_parse_history_adj_close():
    df = yahoo.parse_history(fake_history(), "HYG_ADJ", FETCHED_AT, price_field="Adj Close")
    assert df["value"].iloc[0] == pytest.approx(19.9)
    assert (df["series_id"] == "HYG_ADJ").all()


def test_invalid_price_field_rejected():
    with pytest.raises(ValueError):
        yahoo.parse_history(fake_history(), "X", FETCHED_AT, price_field="Open")


def test_missing_price_column_raises():
    hist = fake_history().drop(columns=["Adj Close"])
    with pytest.raises(FetchError, match="Adj Close"):
        yahoo.parse_history(hist, "HYG_ADJ", FETCHED_AT, price_field="Adj Close")


def test_empty_history_raises():
    empty = fake_history().iloc[0:0]
    with pytest.raises(FetchError, match="empty history"):
        yahoo.parse_history(empty, "NOPE", FETCHED_AT)


def test_fetch_series_wraps_exceptions():
    def boom(ticker):
        raise ValueError("rate limited")

    with pytest.raises(FetchError, match="ValueError: rate limited"):
        yahoo.fetch_series("^VIX", "^VIX", "Close", FETCHED_AT, history_fn=boom)


def test_fetch_series_queries_ticker_and_labels_series_id():
    seen = []

    def hist_fn(ticker):
        seen.append(ticker)
        return fake_history()

    spec = ALL_SPECS["IEF_ADJ"]
    df = yahoo.fetch_series(spec.series_id, spec.key, spec.price_field, FETCHED_AT, history_fn=hist_fn)
    assert seen == ["IEF"]
    assert (df["series_id"] == "IEF_ADJ").all()
    assert df["value"].iloc[0] == pytest.approx(19.9)


def test_yahoo_specs_price_fields():
    fields = {s.series_id: (s.key, s.price_field) for s in specs_for("YAHOO")}
    assert fields["HYG_ADJ"] == ("HYG", "Adj Close")
    assert fields["IEF_ADJ"] == ("IEF", "Adj Close")
    assert "HYG" not in fields and "IEF" not in fields
    for sid in ["^GSPC", "^VIX", "GC=F", "HG=F", "DX-Y.NYB"]:
        assert fields[sid] == (sid, "Close")
