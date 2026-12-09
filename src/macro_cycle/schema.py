"""Unified long-format observation table shared by every fetcher.

Columns
-------
series_id    : str          our identifier for the series (e.g. "T10Y3M", "OECD_CLI_USA", "^VIX")
source       : str          "FRED" | "OECD" | "YAHOO"
period       : datetime64   the period the observation belongs to (monthly data = first day of month)
value        : float64      NaN when the source reports a missing value; never filled (no bfill/ffill)
release_date : datetime64   first-release date when the source provides it, otherwise NaT
fetched_at   : str          ISO-8601 UTC timestamp of the fetch run
"""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd

COLUMNS = ["series_id", "source", "period", "value", "release_date", "fetched_at"]


class FetchError(RuntimeError):
    """A fetch failed. Raised explicitly; callers must log it and never fall back silently."""

    def __init__(self, source: str, series_id: str, message: str):
        self.source = source
        self.series_id = series_id
        self.message = message
        super().__init__(f"[{source}] {series_id}: {message}")


def make_frame(
    series_id: str,
    source: str,
    period: Sequence,
    value: Sequence,
    release_date: Sequence | None,
    fetched_at: str,
) -> pd.DataFrame:
    """Build a frame in the unified schema with normalized dtypes, sorted by period."""
    n = len(period)
    if len(value) != n or (release_date is not None and len(release_date) != n):
        raise ValueError("period, value and release_date must have the same length")
    df = pd.DataFrame(
        {
            "series_id": [series_id] * n,
            "source": [source] * n,
            "period": pd.to_datetime(list(period)).normalize(),
            "value": pd.to_numeric(pd.Series(list(value), dtype="object")).astype("float64").to_numpy(),
            "release_date": pd.to_datetime(list(release_date) if release_date is not None else [None] * n),
            "fetched_at": [fetched_at] * n,
        },
        columns=COLUMNS,
    )
    return df.sort_values("period", kind="stable").reset_index(drop=True)
