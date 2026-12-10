"""Taiwan MOEA export-orders fetcher tests with a fixed mock file (no network)."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
import requests

from macro_cycle.fetchers import moea
from macro_cycle.quality import summarize
from macro_cycle.schema import COLUMNS, FetchError
from macro_cycle.series_specs import ALL_SPECS, specs_for

FIX = Path(__file__).parent / "fixtures"
FETCHED_AT = "2026-12-10T06:00:00+00:00"
ITEMS = {"外銷訂單金額": "TW_EXPORT_ORDERS"}


def sample() -> str:
    return (FIX / "moea_b_sample.csv").read_bytes().decode("utf-8-sig")


def test_spec_maps_to_total_item():
    assert {s.key: s.series_id for s in specs_for("MOEA")} == ITEMS


@pytest.mark.parametrize("roc, expected", [("07301", "1984-01-01"), ("11510", "2026-10-01"), ("8912", "2000-12-01")])
def test_roc_to_period(roc, expected):
    assert moea.roc_to_period(roc) == pd.Timestamp(expected)


@pytest.mark.parametrize("bad", ["11513", "1150", "abcde", "115100"])
def test_roc_to_period_rejects_malformed(bad):
    with pytest.raises(ValueError):
        moea.roc_to_period(bad)


def test_parse_total_and_list_items():
    frames, errors, items = moea.parse_csv(sample(), ITEMS, FETCHED_AT)
    assert not errors and items == ["外銷訂單金額"]
    f = frames["TW_EXPORT_ORDERS"]
    assert list(f.columns) == COLUMNS
    assert list(f["period"].dt.strftime("%Y-%m")) == ["1984-01", "1984-02", "2026-09", "2026-10"]
    assert f["value"].iloc[-1] == 123820
    assert f["release_date"].isna().all() and (f["source"] == "MOEA").all()
    assert summarize(f, ALL_SPECS["TW_EXPORT_ORDERS"], date(2026, 12, 10)).range_check == "PASS"


def test_missing_item_and_wrong_unit_are_errors():
    _, errors, _ = moea.parse_csv(sample().replace("外銷訂單金額", "其他項目"), ITEMS, FETCHED_AT)
    assert "not in file" in errors["TW_EXPORT_ORDERS"].message
    _, errors, _ = moea.parse_csv(sample().replace(",百萬美元,", ",千美元,"), ITEMS, FETCHED_AT)
    assert "unexpected unit" in errors["TW_EXPORT_ORDERS"].message


def test_missing_column_raises():
    with pytest.raises(FetchError, match="missing columns"):
        moea.parse_csv("統計項目,x\n外銷訂單金額,1\n", ITEMS, FETCHED_AT)


class _Resp:
    def __init__(self, status, body=b""):
        self.status_code, self.content, self.headers = status, body, {}


class _Session:
    def __init__(self, outcomes):
        self.outcomes, self.calls = list(outcomes), []

    def get(self, url, headers=None, timeout=None):
        self.calls.append(timeout)
        o = self.outcomes.pop(0)
        if isinstance(o, Exception):
            raise o
        return o


def test_retry_once_then_succeed():
    s = _Session([requests.Timeout("read timed out"), _Resp(200, "﻿a,b\n1,2\n".encode("utf-8"))])
    r = moea.fetch_csv(session=s, sleep_seconds=0)
    assert r.attempts == 2 and r.text.startswith("a,b") and s.calls == [120.0, 120.0]


def test_fails_after_one_retry():
    s = _Session([requests.Timeout("t1"), _Resp(503)])
    with pytest.raises(FetchError, match="failed after 2 attempts: HTTP 503"):
        moea.fetch_csv(session=s, sleep_seconds=0)
    assert len(s.calls) == 2


def test_range_check_fails_outside():
    frames, _, _ = moea.parse_csv(sample(), ITEMS, FETCHED_AT)
    bad = frames["TW_EXPORT_ORDERS"].assign(value=[100.0, 2000.0, 2000.0, 2000.0])
    assert summarize(bad, ALL_SPECS["TW_EXPORT_ORDERS"], date(2026, 12, 10)).range_check.startswith("FAIL")
