"""World Bank Pink Sheet monthly fetcher tests with an in-memory mock workbook (no network)."""

import io
import math
from datetime import date
from pathlib import Path

import openpyxl
import pytest

from macro_cycle import source_config
from macro_cycle.fetchers import worldbank
from macro_cycle.quality import summarize
from macro_cycle.schema import COLUMNS, FetchError
from macro_cycle.series_specs import ALL_SPECS, specs_for

FIX = Path(__file__).parent / "fixtures"
FETCHED_AT = "2026-12-10T06:00:00+00:00"
NAMES = {"Copper": "WB_COPPER", "Gold": "WB_GOLD"}
XLSX_URL = "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx"


def make_xlsx(header=("Crude oil, Brent", "Copper", "Aluminum", "Gold"), units=("($/bbl)", "($/mt)", "($/mt)", "($/troy oz)"),
              rows=(("1960M01", 1.6, 715, 511, 35), ("2026M10", 64.2, 11200, 2600, 3900), ("2026M11", 63.1, 13109, 2700, 3821))) -> bytes:
    wb = openpyxl.Workbook()
    wb.active.title = "Mismatch Details"
    ws = wb.create_sheet("Monthly Prices")
    ws.append(["World Bank Commodity Price Data (The Pink Sheet)"])
    ws.append(["monthly prices in nominal US dollars, 1960 to present"])
    ws.append([])
    ws.append(["Updated on December 02, 2026"])
    ws.append([None, *header])
    ws.append([None, *units])
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_specs_and_default_config():
    assert {s.key: s.series_id for s in specs_for("WB")} == NAMES
    assert source_config.WORLD_BANK_MONTHLY_XLSX_URL is None


def test_find_link_in_real_page_snippet():
    html = (FIX / "wb_commodity_page_snippet.html").read_text(encoding="utf-8")
    assert worldbank.find_xlsx_link(html) == XLSX_URL


def test_no_link_or_ambiguous_link_is_error():
    with pytest.raises(FetchError, match="found 0"):
        worldbank.find_xlsx_link('<a href="https://x/CMO-Historical-Data-Annual.xlsx">a</a>')
    two = '<a href="https://a/1/CMO-Historical-Data-Monthly.xlsx"></a><a href="https://a/2/CMO-Historical-Data-Monthly.xlsx"></a>'
    with pytest.raises(FetchError, match="found 2"):
        worldbank.find_xlsx_link(two)


def test_parse_by_header_name_not_position():
    frames, errors, units = worldbank.parse_xlsx(make_xlsx(), NAMES, FETCHED_AT)
    assert not errors and units == {"WB_COPPER": "($/mt)", "WB_GOLD": "($/troy oz)"}
    cu, au = frames["WB_COPPER"], frames["WB_GOLD"]
    assert list(cu.columns) == COLUMNS
    assert list(cu["period"].dt.strftime("%Y-%m")) == ["1960-01", "2026-10", "2026-11"]
    assert list(cu["value"]) == [715, 11200, 13109] and list(au["value"]) == [35, 3900, 3821]
    # reorder columns: same result
    frames2, _, _ = worldbank.parse_xlsx(make_xlsx(header=("Gold", "Copper", "Aluminum", "Crude oil, Brent"),
                                                   units=("($/troy oz)", "($/mt)", "($/mt)", "($/bbl)"),
                                                   rows=(("1960M01", 35, 715, 511, 1.6),)), NAMES, FETCHED_AT)
    assert frames2["WB_GOLD"]["value"].iloc[0] == 35 and frames2["WB_COPPER"]["value"].iloc[0] == 715
    for sid, f in frames.items():
        q = summarize(f, ALL_SPECS[sid], date(2026, 12, 10), source_units=units[sid])
        assert q.passed, (sid, q.range_check, q.unit_check)
        assert f["release_date"].isna().all() and (f["source"] == "WB").all()


def test_missing_tokens_are_nan_other_text_is_error():
    rows = (("1960M01", 1.6, "…", 511, 35), ("1960M02", 1.6, 700, 511, "abc"))
    frames, errors, _ = worldbank.parse_xlsx(make_xlsx(rows=rows), NAMES, FETCHED_AT)
    assert math.isnan(frames["WB_COPPER"]["value"].iloc[0])
    assert "WB_GOLD" in errors and "non-numeric" in errors["WB_GOLD"].message


def test_missing_header_and_unit_mismatch():
    frames, errors, _ = worldbank.parse_xlsx(make_xlsx(header=("Crude oil, Brent", "Copper", "Aluminum", "Silver")), NAMES, FETCHED_AT)
    assert "WB_GOLD" in errors and "found 0 times" in errors["WB_GOLD"].message and "WB_COPPER" in frames
    frames, _, units = worldbank.parse_xlsx(make_xlsx(units=("($/bbl)", "(¢/lb)", "($/mt)", "($/troy oz)")), NAMES, FETCHED_AT)
    q = summarize(frames["WB_COPPER"], ALL_SPECS["WB_COPPER"], date(2026, 12, 10), source_units=units["WB_COPPER"])
    assert q.unit_check.startswith("FAIL")


def test_missing_sheet_is_error():
    wb = openpyxl.Workbook()
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(FetchError, match="sheet 'Monthly Prices' not found"):
        worldbank.parse_xlsx(buf.getvalue(), NAMES, FETCHED_AT)


class _R:
    def __init__(self, status, text="", content=b""):
        self.status_code, self.text, self.content, self.headers = status, text, content, {"Last-Modified": "x"}


class _S:
    def __init__(self, routes):
        self.routes, self.urls = routes, []

    def get(self, url, headers=None, timeout=None):
        self.urls.append(url)
        return self.routes[url]


def test_fetch_resolves_link_from_page():
    html = (FIX / "wb_commodity_page_snippet.html").read_text(encoding="utf-8")
    s = _S({worldbank.PAGE_URL: _R(200, text=html), XLSX_URL: _R(200, content=b"xlsx")})
    r = worldbank.fetch_xlsx(session=s)
    assert s.urls == [worldbank.PAGE_URL, XLSX_URL] and r.url_origin == "page" and r.content == b"xlsx"


def test_manual_url_takes_precedence():
    s = _S({"https://manual/CMO-Historical-Data-Monthly.xlsx": _R(200, content=b"m")})
    r = worldbank.fetch_xlsx(manual_url="https://manual/CMO-Historical-Data-Monthly.xlsx", session=s)
    assert s.urls == ["https://manual/CMO-Historical-Data-Monthly.xlsx"] and r.url_origin == "manual"


def test_page_without_link_does_not_fall_back():
    s = _S({worldbank.PAGE_URL: _R(200, text="<html>no links</html>")})
    with pytest.raises(FetchError, match="found 0"):
        worldbank.fetch_xlsx(session=s)
    assert s.urls == [worldbank.PAGE_URL]
