"""FRED official API fetcher.

- `value` is the latest-vintage observation (design doc: first version uses final revised values).
- `release_date` is the observation's first-release date from ALFRED (output_type=4, initial
  release only). ALFRED only tracks vintages from a series-specific date onward; observations
  released before that have no known release date and are left as NaT.
- FRED caps an output_type=4 request at 2000 vintage dates, so long daily series are queried
  in vintage-date chunks and the earliest realtime_start per observation is kept.
- Missing values (".") stay NaN. Nothing is filled.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import requests

from macro_cycle.schema import FetchError, make_frame

SOURCE = "FRED"
BASE_URL = "https://api.stlouisfed.org/fred"
MAX_VINTAGES_PER_REQUEST = 2000
_PAGE_LIMIT = 10_000  # vintagedates page size (API max)


@dataclass
class FredSeriesMeta:
    units: str
    frequency: str
    observation_start: str
    observation_end: str
    last_updated: str


class FredClient:
    def __init__(self, api_key: str, session: requests.Session | None = None, timeout: float = 60.0):
        if not api_key:
            raise FetchError(SOURCE, "*", "FRED_API_KEY is missing")
        self._key = api_key
        self._session = session or requests.Session()
        self._timeout = timeout

    def _redact(self, text: str) -> str:
        return text.replace(self._key, "***")

    def _get(self, endpoint: str, series_id: str, **params) -> dict:
        params = {**params, "series_id": series_id, "api_key": self._key, "file_type": "json"}
        try:
            resp = self._session.get(f"{BASE_URL}/{endpoint}", params=params, timeout=self._timeout)
        except requests.RequestException as exc:  # message may contain the URL (and key)
            raise FetchError(SOURCE, series_id, self._redact(f"{endpoint}: {type(exc).__name__}: {exc}")) from None
        try:
            payload = resp.json()
        except ValueError:
            raise FetchError(SOURCE, series_id, f"{endpoint}: HTTP {resp.status_code}, non-JSON response") from None
        if resp.status_code != 200 or "error_code" in payload:
            msg = payload.get("error_message", "") if isinstance(payload, dict) else ""
            raise FetchError(SOURCE, series_id, self._redact(f"{endpoint}: HTTP {resp.status_code}: {msg}"))
        return payload

    def series_meta(self, series_id: str) -> FredSeriesMeta:
        payload = self._get("series", series_id)
        return parse_series_meta(payload, series_id)

    def observations(self, series_id: str) -> list[dict]:
        payload = self._get("series/observations", series_id)
        obs = payload.get("observations")
        if obs is None:
            raise FetchError(SOURCE, series_id, "observations: response has no 'observations'")
        if int(payload.get("count", len(obs))) != len(obs):
            raise FetchError(SOURCE, series_id, f"observations: count {payload.get('count')} != returned {len(obs)}")
        return obs

    def vintage_dates(self, series_id: str) -> list[str]:
        dates: list[str] = []
        offset = 0
        while True:
            payload = self._get(
                "series/vintagedates", series_id,
                realtime_start="1776-07-04", realtime_end="9999-12-31", limit=_PAGE_LIMIT, offset=offset,
            )
            page = payload.get("vintage_dates", [])
            dates.extend(page)
            offset += len(page)
            if not page or offset >= int(payload.get("count", offset)):
                return dates

    def initial_release(self, series_id: str, realtime_start: str, realtime_end: str) -> list[dict]:
        payload = self._get(
            "series/observations", series_id,
            output_type=4, realtime_start=realtime_start, realtime_end=realtime_end,
        )
        return payload.get("observations", [])


def parse_series_meta(payload: dict, series_id: str) -> FredSeriesMeta:
    seriess = payload.get("seriess") or []
    if not seriess:
        raise FetchError(SOURCE, series_id, "series: no metadata returned")
    s = seriess[0]
    return FredSeriesMeta(
        units=s.get("units", ""),
        frequency=s.get("frequency_short", ""),
        observation_start=s.get("observation_start", ""),
        observation_end=s.get("observation_end", ""),
        last_updated=s.get("last_updated", ""),
    )


def parse_observations(obs: list[dict]) -> pd.DataFrame:
    """FRED observations -> DataFrame[period, value]; '.' becomes NaN."""
    df = pd.DataFrame(obs, columns=["date", "value"])
    return pd.DataFrame(
        {
            "period": pd.to_datetime(df["date"]),
            "value": pd.to_numeric(df["value"].replace(".", None), errors="raise").astype("float64"),
        }
    )


def vintage_windows(vintages: list[str], size: int = MAX_VINTAGES_PER_REQUEST) -> list[tuple[str, str]]:
    """Split sorted vintage dates into (start, end) windows of at most `size` vintages each."""
    v = sorted(vintages)
    return [(v[i], v[min(i + size, len(v)) - 1]) for i in range(0, len(v), size)]


def parse_initial_release(chunks: list[list[dict]]) -> pd.Series:
    """Earliest realtime_start per observation date across chunks -> Series(period -> release_date)."""
    rows = [(o["date"], o["realtime_start"]) for chunk in chunks for o in chunk]
    if not rows:
        return pd.Series(dtype="datetime64[ns]")
    df = pd.DataFrame(rows, columns=["date", "realtime_start"])
    df["date"] = pd.to_datetime(df["date"])
    df["realtime_start"] = pd.to_datetime(df["realtime_start"])
    return df.groupby("date")["realtime_start"].min()


def build_frame(series_id: str, obs: list[dict], release: pd.Series, fetched_at: str) -> pd.DataFrame:
    values = parse_observations(obs)
    release_dates = values["period"].map(release)
    return make_frame(series_id, SOURCE, values["period"], values["value"], release_dates, fetched_at)


def fetch_series(client: FredClient, series_id: str, fetched_at: str) -> tuple[pd.DataFrame, FredSeriesMeta, dict]:
    """Fetch one series. Returns (frame, metadata, info) where info records release-date coverage."""
    meta = client.series_meta(series_id)
    obs = client.observations(series_id)
    vintages = client.vintage_dates(series_id)
    windows = vintage_windows(vintages)
    chunks = [client.initial_release(series_id, start, end) for start, end in windows]
    release = parse_initial_release(chunks)
    frame = build_frame(series_id, obs, release, fetched_at)
    info = {
        "vintage_count": len(vintages),
        "first_vintage": min(vintages) if vintages else None,
        "release_requests": len(windows),
    }
    return frame, meta, info
