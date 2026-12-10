"""Taiwan NDC monitoring-indicator fetcher tests with a fixed mock ZIP (no network)."""

import io
import math
import zipfile
from datetime import date
from pathlib import Path

import pytest

from macro_cycle.fetchers import ndc
from macro_cycle.quality import summarize
from macro_cycle.schema import COLUMNS, FetchError
from macro_cycle.series_specs import ALL_SPECS, specs_for

FIX = Path(__file__).parent / "fixtures"
FETCHED_AT = "2026-12-10T06:00:00+00:00"
COLS = {"景氣對策信號綜合分數": "NDC_SIGNAL_SCORE", "景氣對策信號": "NDC_SIGNAL_LIGHT"}


def csv_text() -> str:
    return (FIX / "ndc_signal_sample.csv").read_text(encoding="utf-8")


def make_zip(text: str, member: str = ndc.MEMBER) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(member, "﻿" + text)
        z.writestr("manifest.csv", "x\n")
    return buf.getvalue()


def test_specs():
    assert {s.key: s.series_id for s in specs_for("NDC")} == COLS
    assert (ALL_SPECS["NDC_SIGNAL_SCORE"].min_value, ALL_SPECS["NDC_SIGNAL_SCORE"].max_value) == (9.0, 45.0)
    assert (ALL_SPECS["NDC_SIGNAL_LIGHT"].min_value, ALL_SPECS["NDC_SIGNAL_LIGHT"].max_value) == (1.0, 5.0)


def test_parse_score_and_light_codes():
    frames, errors = ndc.parse_zip(make_zip(csv_text()), COLS, FETCHED_AT)
    assert not errors
    score, light = frames["NDC_SIGNAL_SCORE"], frames["NDC_SIGNAL_LIGHT"]
    assert list(score.columns) == COLUMNS
    assert list(score["period"].dt.strftime("%Y%m")) == ["198201", "198312", "198401", "198403", "198406", "198411", "198501", "202609", "202610"]
    assert list(score["value"].iloc[2:]) == [42, 37, 30, 21, 16, 41, 40]
    # 紅 黃紅 綠 黃藍(with trailing space) 藍 紅 紅
    assert list(light["value"].iloc[2:]) == [5, 4, 3, 2, 1, 5, 5]
    for f in (score, light):
        assert f["release_date"].isna().all() and (f["source"] == "NDC").all()
        assert summarize(f, ALL_SPECS[f["series_id"].iloc[0]], date(2026, 12, 10)).range_check == "PASS"


def test_dash_placeholder_is_missing_not_zero():
    frames, _ = ndc.parse_zip(make_zip(csv_text()), COLS, FETCHED_AT)
    for f in frames.values():
        assert f["value"].iloc[:2].isna().all()
        assert (f["value"].dropna() != 0).all()
    q = summarize(frames["NDC_SIGNAL_SCORE"], ALL_SPECS["NDC_SIGNAL_SCORE"], date(2026, 12, 10))
    # rows are kept as NaN (not dropped); the quality log counts them as missing
    assert q.n_missing == 2 and str(q.first_period) == "1982-01-01"


@pytest.mark.parametrize("s, code", [("藍", 1), (" 黃藍 ", 2), ("綠\t", 3), ("黃紅", 4), ("紅", 5)])
def test_light_to_code(s, code):
    assert ndc.light_to_code(s) == code


def test_light_dash_is_nan():
    assert math.isnan(ndc.light_to_code(" - "))


def test_unknown_light_is_error():
    text = csv_text().replace(",40,紅", ",40,橘")
    frames, errors = ndc.parse_zip(make_zip(text), COLS, FETCHED_AT)
    assert "NDC_SIGNAL_LIGHT" in errors and "unknown light" in errors["NDC_SIGNAL_LIGHT"].message
    assert "NDC_SIGNAL_SCORE" in frames


def test_missing_member_and_column():
    with pytest.raises(FetchError, match="cannot read member"):
        ndc.parse_zip(make_zip(csv_text(), member="other.csv"), COLS, FETCHED_AT)
    text = csv_text().replace('"景氣對策信號綜合分數"', '"x"')
    _, errors = ndc.parse_zip(make_zip(text), COLS, FETCHED_AT)
    assert "not in" in errors["NDC_SIGNAL_SCORE"].message


def test_resolve_download_url_from_api_json():
    api = {"success": True, "result": {"distribution": [{"resourceFormat": "ZIP", "resourceDownloadUrl": "https://ws.ndc.gov.tw/Download.ashx?u=abc"}]}}
    assert ndc.resolve_download_url(api) == "https://ws.ndc.gov.tw/Download.ashx?u=abc"
    with pytest.raises(FetchError, match="exactly 1 ZIP"):
        ndc.resolve_download_url({"result": {"distribution": []}})
    with pytest.raises(FetchError, match="no result.distribution"):
        ndc.resolve_download_url({"success": False})


def test_fetch_zip_uses_url_from_api():
    content = make_zip(csv_text())

    class R:
        def __init__(self, status, body=b"", js=None):
            self.status_code, self.content, self._js = status, body, js

        def json(self):
            return self._js

    class S:
        def __init__(self):
            self.urls = []

        def get(self, url, headers=None, timeout=None):
            self.urls.append(url)
            if url == ndc.DATASET_API_URL:
                return R(200, js={"result": {"distribution": [{"resourceFormat": "ZIP", "resourceDownloadUrl": "https://example/z?u=new"}]}})
            return R(200, content)

    s = S()
    resp = ndc.fetch_zip(session=s)
    assert s.urls == [ndc.DATASET_API_URL, "https://example/z?u=new"]
    assert resp.download_url == "https://example/z?u=new" and resp.content == content and resp.member_time
