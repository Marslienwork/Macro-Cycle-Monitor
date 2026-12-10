"""Taiwan Ministry of Economic Affairs: export orders (外銷訂單), open-data CSV.

- Endpoint (data.gov.tw dataset 6845): https://service.moea.gov.tw/EE520/opendata/b.csv
- The server is slow (about 60 s per download observed 2026-12-10): timeout 120 s, at most
  one retry. A failure after the retry is a FetchError; nothing is substituted.
- Columns: 統計項目, 資料期(民國年) (ROC year-month, e.g. "11510" = 2026-10),
  統計值(美元) in 百萬美元, 統計值(新台幣) in 新臺幣億元.
- Only the USD total is stored this round. Year-over-year growth belongs to the calculation layer.
- No release date is provided, so `release_date` is NaT.
"""

from __future__ import annotations

import io
import time
from dataclasses import dataclass

import pandas as pd
import requests

from macro_cycle.schema import FetchError, make_frame

SOURCE = "MOEA"
CSV_URL = "https://service.moea.gov.tw/EE520/opendata/b.csv"
TIMEOUT_SECONDS = 120.0
MAX_RETRIES = 1
ITEM_COL = "統計項目"
PERIOD_COL = "資料期(民國年)"
VALUE_COL = "統計值(美元)"
UNIT_COL = "計量單位(美元)"
EXPECTED_UNIT = "百萬美元"
_HEADERS = {"User-Agent": "Macro-Cycle-Monitor data fetcher"}


@dataclass
class MoeaResponse:
    text: str
    attempts: int
    last_modified: str | None
    content: bytes = b""


def fetch_csv(session: requests.Session | None = None, timeout: float = TIMEOUT_SECONDS,
              max_retries: int = MAX_RETRIES, sleep_seconds: float = 5.0) -> MoeaResponse:
    session = session or requests.Session()
    last_error = ""
    for attempt in range(1, max_retries + 2):
        try:
            resp = session.get(CSV_URL, headers=_HEADERS, timeout=timeout)
            if resp.status_code == 200:
                text = resp.content.decode("utf-8-sig")
                return MoeaResponse(text, attempt, resp.headers.get("Last-Modified"), resp.content)
            last_error = f"HTTP {resp.status_code}"
        except requests.RequestException as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt <= max_retries:
            time.sleep(sleep_seconds)
    raise FetchError(SOURCE, "b.csv", f"failed after {max_retries + 1} attempts: {last_error}")


def roc_to_period(value: str) -> pd.Timestamp:
    """'11510' -> 2026-10-01 (ROC year + 1911). Raises ValueError on malformed input."""
    s = str(value).strip().zfill(5)
    if len(s) != 5 or not s.isdigit():
        raise ValueError(f"malformed ROC year-month: {value!r}")
    year, month = int(s[:3]) + 1911, int(s[3:])
    if not 1 <= month <= 12:
        raise ValueError(f"month out of range in {value!r}")
    return pd.Timestamp(year=year, month=month, day=1)


def parse_csv(text: str, item_to_series: dict[str, str], fetched_at: str) -> tuple[dict[str, pd.DataFrame], dict[str, FetchError], list[str]]:
    """Returns ({series_id: frame}, {series_id: error}, all item names found in the file)."""
    raw = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    missing = {ITEM_COL, PERIOD_COL, VALUE_COL, UNIT_COL} - set(raw.columns)
    if missing:
        raise FetchError(SOURCE, "b.csv", f"missing columns {sorted(missing)}; columns: {list(raw.columns)}")
    items = list(dict.fromkeys(raw[ITEM_COL].str.strip()))

    frames: dict[str, pd.DataFrame] = {}
    errors: dict[str, FetchError] = {}
    for item, series_id in item_to_series.items():
        part = raw[raw[ITEM_COL].str.strip() == item]
        if part.empty:
            errors[series_id] = FetchError(SOURCE, series_id, f"item '{item}' not in file; items: {items}")
            continue
        units = sorted(part[UNIT_COL].str.strip().unique())
        if units != [EXPECTED_UNIT]:
            errors[series_id] = FetchError(SOURCE, series_id, f"unexpected unit {units} (expected ['{EXPECTED_UNIT}'])")
            continue
        try:
            period = [roc_to_period(v) for v in part[PERIOD_COL]]
            value = pd.to_numeric(part[VALUE_COL].str.replace(",", "").str.strip().replace({"": None, "-": None}), errors="raise")
        except (ValueError, TypeError) as exc:
            errors[series_id] = FetchError(SOURCE, series_id, f"parse error: {exc}")
            continue
        if pd.Series(period).duplicated().any():
            errors[series_id] = FetchError(SOURCE, series_id, "duplicate periods")
            continue
        frames[series_id] = make_frame(series_id, SOURCE, period, value, None, fetched_at)
    return frames, errors, items
