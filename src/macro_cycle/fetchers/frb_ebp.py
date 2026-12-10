"""Federal Reserve Board: Gilchrist-Zakrajsek (GZ) credit spread and excess bond premium (EBP).

Source: FEDS Notes "Updating the Recession Risk and the Excess Bond Premium" (2016-10-06),
which posts the series as a CSV at a permanent URL, updated monthly ("sometime after 10:00 a.m.
on the fourth business day of each month"); "the entire history of the EBP may revise each month".

- File columns (observed 2026-12-10): date, gz_spread, ebp, est_prob. One series per value column.
- The file carries no release date, so `release_date` is NaT. The HTTP Last-Modified header is
  returned for the quality log only; it dates the latest file, not individual observations.
- A configured column missing from the file is reported as a FetchError for that series;
  nothing is substituted.
- Because the whole history may revise, every downloaded file is archived byte-for-byte as
  data/raw/ebp_vintages/ebp_<download date>.csv, unless it is identical to the most recent
  archived file (then nothing is written and the log says "未變更").
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import requests

from macro_cycle.schema import FetchError, make_frame

SOURCE = "FRB"
CSV_URL = "https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv"
_HEADERS = {"User-Agent": "Macro-Cycle-Monitor data fetcher"}


@dataclass
class EbpResponse:
    text: str
    last_modified: str | None
    content: bytes = b""


@dataclass
class VintageResult:
    status: str  # "saved" or "unchanged"
    path: Path  # file written, or the identical existing file


def latest_vintage(vintage_dir: Path) -> Path | None:
    files = sorted(Path(vintage_dir).glob("ebp_*.csv"))  # names sort chronologically
    return files[-1] if files else None


def save_vintage(content: bytes, vintage_dir: Path, download_date: str, time_label: str) -> VintageResult:
    """Archive the raw file unless identical to the latest archived one.

    download_date is YYYY-MM-DD; if a different file for the same date already exists, the
    new one is written as ebp_<date>_<time_label>.csv so no downloaded version is overwritten.
    """
    vintage_dir = Path(vintage_dir)
    latest = latest_vintage(vintage_dir)
    if latest is not None and latest.read_bytes() == content:
        return VintageResult("unchanged", latest)
    vintage_dir.mkdir(parents=True, exist_ok=True)
    path = vintage_dir / f"ebp_{download_date}.csv"
    if path.exists():
        path = vintage_dir / f"ebp_{download_date}_{time_label}.csv"
    path.write_bytes(content)
    return VintageResult("saved", path)


def fetch_csv(session: requests.Session | None = None, timeout: float = 60.0) -> EbpResponse:
    session = session or requests.Session()
    try:
        resp = session.get(CSV_URL, headers=_HEADERS, timeout=timeout)
    except requests.RequestException as exc:
        raise FetchError(SOURCE, "ebp_csv", f"{type(exc).__name__}: {exc}") from None
    if resp.status_code != 200:
        raise FetchError(SOURCE, "ebp_csv", f"HTTP {resp.status_code}")
    return EbpResponse(resp.text, resp.headers.get("Last-Modified"), resp.content)


def parse_csv(text: str, column_to_series: dict[str, str], fetched_at: str) -> tuple[dict[str, pd.DataFrame], dict[str, FetchError]]:
    """Parse the EBP CSV. Returns ({series_id: frame}, {series_id: error})."""
    try:
        raw = pd.read_csv(io.StringIO(text), dtype=str)
    except Exception as exc:
        raise FetchError(SOURCE, "ebp_csv", f"unparseable CSV: {type(exc).__name__}: {exc}") from None
    if "date" not in raw.columns:
        raise FetchError(SOURCE, "ebp_csv", f"no 'date' column; columns: {list(raw.columns)}")
    try:
        period = pd.to_datetime(raw["date"], format="%Y-%m-%d")
    except (ValueError, TypeError) as exc:
        raise FetchError(SOURCE, "ebp_csv", f"bad date values: {exc}") from None
    if period.duplicated().any():
        raise FetchError(SOURCE, "ebp_csv", "duplicate dates")

    frames: dict[str, pd.DataFrame] = {}
    errors: dict[str, FetchError] = {}
    for column, series_id in column_to_series.items():
        if column not in raw.columns:
            errors[series_id] = FetchError(SOURCE, series_id, f"column '{column}' not in file; columns: {list(raw.columns)}")
            continue
        try:
            value = pd.to_numeric(raw[column], errors="raise")
        except (ValueError, TypeError) as exc:
            errors[series_id] = FetchError(SOURCE, series_id, f"non-numeric values in '{column}': {exc}")
            continue
        frames[series_id] = make_frame(series_id, SOURCE, period, value, None, fetched_at)
    return frames, errors
