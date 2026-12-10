"""Taiwan National Development Council: business-cycle monitoring indicator (景氣對策信號).

- The download URL is not hard-coded: it is read from the open-data platform API
  (data.gov.tw/api/v2/rest/dataset/6099, field distribution[].resourceDownloadUrl) on every run.
- The download is a ZIP; the member `景氣指標與燈號.csv` holds Date (YYYYMM),
  景氣對策信號綜合分數 (composite score) and 景氣對策信號 (light, as text).
- Lights are converted to numeric codes 藍=1, 黃藍=2, 綠=3, 黃紅=4, 紅=5 after stripping
  surrounding whitespace (the file contains e.g. "黃藍 "). An unknown string is an error.
- "-" placeholders (1982-01..1983-12 in the file) are missing values (NaN), never 0.
- The NDC revises history on each monthly release; no release date is provided (`release_date` NaT).
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass

import pandas as pd
import requests

from macro_cycle.schema import FetchError, make_frame

SOURCE = "NDC"
DATASET_API_URL = "https://data.gov.tw/api/v2/rest/dataset/6099"
MEMBER = "景氣指標與燈號.csv"
DATE_COL = "Date"
SCORE_COL = "景氣對策信號綜合分數"
LIGHT_COL = "景氣對策信號"
LIGHT_CODES = {"藍": 1, "黃藍": 2, "綠": 3, "黃紅": 4, "紅": 5}
MISSING_TOKENS = {"-", ""}
_HEADERS = {"User-Agent": "Macro-Cycle-Monitor data fetcher"}


@dataclass
class NdcResponse:
    content: bytes
    download_url: str
    member_time: str  # timestamp of the CSV inside the ZIP


def resolve_download_url(api_json: dict) -> str:
    """Pick the single ZIP distribution's download URL from the dataset API response."""
    try:
        dists = api_json["result"]["distribution"]
    except (KeyError, TypeError):
        raise FetchError(SOURCE, "dataset 6099", "API response has no result.distribution") from None
    urls = [d.get("resourceDownloadUrl") for d in dists if str(d.get("resourceFormat", "")).upper() == "ZIP"]
    urls = [u for u in urls if u]
    if len(urls) != 1:
        raise FetchError(SOURCE, "dataset 6099", f"expected exactly 1 ZIP distribution, found {len(urls)}")
    return urls[0]


def fetch_zip(session: requests.Session | None = None, timeout: float = 120.0) -> NdcResponse:
    session = session or requests.Session()
    try:
        meta = session.get(DATASET_API_URL, headers=_HEADERS, timeout=60)
        if meta.status_code != 200:
            raise FetchError(SOURCE, "dataset 6099", f"dataset API HTTP {meta.status_code}")
        url = resolve_download_url(meta.json())
        resp = session.get(url, headers=_HEADERS, timeout=timeout)
    except requests.RequestException as exc:
        raise FetchError(SOURCE, "dataset 6099", f"{type(exc).__name__}: {exc}") from None
    except ValueError as exc:  # invalid JSON
        raise FetchError(SOURCE, "dataset 6099", f"dataset API returned invalid JSON: {exc}") from None
    if resp.status_code != 200:
        raise FetchError(SOURCE, "dataset 6099", f"download HTTP {resp.status_code}")
    member_time = ""
    try:
        with zipfile.ZipFile(io.BytesIO(resp.content)) as z:
            info = z.getinfo(MEMBER)
            member_time = "%04d-%02d-%02d %02d:%02d:%02d" % info.date_time
    except (zipfile.BadZipFile, KeyError) as exc:
        raise FetchError(SOURCE, "dataset 6099", f"bad ZIP or missing member '{MEMBER}': {exc}") from None
    return NdcResponse(resp.content, url, member_time)


def light_to_code(value: str) -> float:
    s = str(value).strip()
    if s in MISSING_TOKENS:
        return float("nan")
    if s not in LIGHT_CODES:
        raise ValueError(f"unknown light string {value!r}")
    return float(LIGHT_CODES[s])


def parse_zip(content: bytes, column_to_series: dict[str, str], fetched_at: str) -> tuple[dict[str, pd.DataFrame], dict[str, FetchError]]:
    """Returns ({series_id: frame}, {series_id: error}). Keys of column_to_series are CSV column names."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            text = z.read(MEMBER).decode("utf-8-sig")
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError) as exc:
        raise FetchError(SOURCE, MEMBER, f"cannot read member: {exc}") from None
    raw = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    if DATE_COL not in raw.columns:
        raise FetchError(SOURCE, MEMBER, f"no '{DATE_COL}' column; columns: {list(raw.columns)}")
    try:
        period = pd.to_datetime(raw[DATE_COL].str.strip(), format="%Y%m")
    except (ValueError, TypeError) as exc:
        raise FetchError(SOURCE, MEMBER, f"bad Date values: {exc}") from None
    if period.duplicated().any():
        raise FetchError(SOURCE, MEMBER, "duplicate dates")

    frames: dict[str, pd.DataFrame] = {}
    errors: dict[str, FetchError] = {}
    for column, series_id in column_to_series.items():
        if column not in raw.columns:
            errors[series_id] = FetchError(SOURCE, series_id, f"column '{column}' not in {MEMBER}; columns: {list(raw.columns)}")
            continue
        col = raw[column]
        try:
            if column == LIGHT_COL:
                value = col.map(light_to_code).astype(float)
            else:
                stripped = col.str.strip()
                value = pd.to_numeric(stripped.where(~stripped.isin(MISSING_TOKENS)), errors="raise")
        except (ValueError, TypeError) as exc:
            errors[series_id] = FetchError(SOURCE, series_id, f"parse error in '{column}': {exc}")
            continue
        frames[series_id] = make_frame(series_id, SOURCE, period, value, None, fetched_at)
    return frames, errors
