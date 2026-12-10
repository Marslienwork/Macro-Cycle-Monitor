"""World Bank Commodity Price Data (Pink Sheet), monthly: CMO-Historical-Data-Monthly.xlsx.

- The file URL contains a hash and a year code that change over time, so it is not hard-coded.
  Each run parses the latest link from the official commodity-markets page. If no link (or
  more than one distinct link) is found, that is a FetchError; no older URL is used instead.
- An optional manual URL (macro_cycle.source_config.WORLD_BANK_MONTHLY_XLSX_URL) takes
  precedence when set; the run log records which URL was used and how it was chosen.
- Sheet "Monthly Prices": a header row of commodity names, a units row below it, then data
  rows with periods like "1960M01". Columns are located by header name, never by position.
- Placeholder strings for missing values ("…", "..", "") become NaN; any other non-numeric
  cell is an error. No release date per observation (`release_date` NaT).
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

import pandas as pd
import requests

from macro_cycle.schema import FetchError, make_frame

SOURCE = "WB"
PAGE_URL = "https://www.worldbank.org/en/research/commodity-markets"
FILE_NAME = "CMO-Historical-Data-Monthly.xlsx"
SHEET = "Monthly Prices"
MISSING_TOKENS = {"…", "...", "..", ""}
_HEADER_SCAN_ROWS = 30
_HEADERS = {"User-Agent": "Macro-Cycle-Monitor data fetcher"}
_LINK_RE = re.compile(r'href="([^"]*' + re.escape(FILE_NAME) + r')"')


@dataclass
class WbResponse:
    content: bytes
    url: str
    url_origin: str  # "manual" or "page"
    last_modified: str | None


def find_xlsx_link(html: str) -> str:
    links = sorted(set(_LINK_RE.findall(html)))
    if len(links) != 1:
        raise FetchError(SOURCE, FILE_NAME, f"expected exactly 1 link to {FILE_NAME} on {PAGE_URL}, found {len(links)}: {links}")
    link = links[0]
    if link.startswith("//"):
        link = "https:" + link
    if not link.startswith("https://"):
        raise FetchError(SOURCE, FILE_NAME, f"unexpected link form: {link}")
    return link


def fetch_xlsx(manual_url: str | None = None, session: requests.Session | None = None, timeout: float = 120.0) -> WbResponse:
    session = session or requests.Session()
    try:
        if manual_url:
            url, origin = manual_url, "manual"
        else:
            page = session.get(PAGE_URL, headers=_HEADERS, timeout=60)
            if page.status_code != 200:
                raise FetchError(SOURCE, FILE_NAME, f"commodity-markets page HTTP {page.status_code}")
            url, origin = find_xlsx_link(page.text), "page"
        resp = session.get(url, headers=_HEADERS, timeout=timeout)
    except requests.RequestException as exc:
        raise FetchError(SOURCE, FILE_NAME, f"{type(exc).__name__}: {exc}") from None
    if resp.status_code != 200:
        raise FetchError(SOURCE, FILE_NAME, f"download HTTP {resp.status_code} ({url})")
    return WbResponse(resp.content, url, origin, resp.headers.get("Last-Modified"))


def _locate_header(rows: list[tuple], names: list[str]) -> int:
    for i, row in enumerate(rows[:_HEADER_SCAN_ROWS]):
        cells = [str(c).strip() if c is not None else "" for c in row]
        if any(n in cells for n in names):
            return i
    raise FetchError(SOURCE, SHEET, f"no header row containing any of {names} in the first {_HEADER_SCAN_ROWS} rows")


def _to_number(v):
    if v is None:
        return float("nan")
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if s in MISSING_TOKENS:
        return float("nan")
    return float(s)  # raises ValueError for anything else


def parse_xlsx(content: bytes, name_to_series: dict[str, str], fetched_at: str) -> tuple[dict[str, pd.DataFrame], dict[str, FetchError], dict[str, str]]:
    """Returns ({series_id: frame}, {series_id: error}, {series_id: units string from the file})."""
    import openpyxl  # imported lazily so modules not using Excel do not need it

    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise FetchError(SOURCE, FILE_NAME, f"cannot open workbook: {type(exc).__name__}: {exc}") from None
    if SHEET not in wb.sheetnames:
        raise FetchError(SOURCE, FILE_NAME, f"sheet '{SHEET}' not found; sheets: {wb.sheetnames}")
    rows = list(wb[SHEET].iter_rows(values_only=True))
    wb.close()

    header_idx = _locate_header(rows, list(name_to_series))
    header = [str(c).strip() if c is not None else "" for c in rows[header_idx]]
    units_row = rows[header_idx + 1] if header_idx + 1 < len(rows) else ()
    data = [r for r in rows[header_idx + 2:] if r and r[0] is not None and str(r[0]).strip()]
    try:
        period = pd.to_datetime([str(r[0]).strip() for r in data], format="%YM%m")
    except (ValueError, TypeError) as exc:
        raise FetchError(SOURCE, SHEET, f"bad period labels: {exc}") from None
    if pd.Series(period).duplicated().any():
        raise FetchError(SOURCE, SHEET, "duplicate periods")

    frames: dict[str, pd.DataFrame] = {}
    errors: dict[str, FetchError] = {}
    units: dict[str, str] = {}
    for name, series_id in name_to_series.items():
        cols = [j for j, h in enumerate(header) if h == name]
        if len(cols) != 1:
            errors[series_id] = FetchError(SOURCE, series_id, f"header '{name}' found {len(cols)} times in '{SHEET}' (expected 1)")
            continue
        j = cols[0]
        units[series_id] = str(units_row[j]).strip() if j < len(units_row) and units_row[j] is not None else ""
        try:
            value = [_to_number(r[j] if j < len(r) else None) for r in data]
        except ValueError as exc:
            errors[series_id] = FetchError(SOURCE, series_id, f"non-numeric value in '{name}': {exc}")
            continue
        frames[series_id] = make_frame(series_id, SOURCE, period, value, None, fetched_at)
    return frames, errors, units
