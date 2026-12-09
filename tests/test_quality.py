"""Quality summary and log rendering tests (no network)."""

from datetime import date

import numpy as np
import pytest

from macro_cycle.quality import render_log, summarize, write_log
from macro_cycle.schema import make_frame
from macro_cycle.series_specs import ALL_SPECS

FETCHED_AT = "2026-12-09T06:00:00+00:00"


def frame(values, release=None, sid="^VIX"):
    periods = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"][: len(values)]
    return make_frame(sid, "YAHOO", periods, values, release, FETCHED_AT)


def test_summary_counts_and_staleness():
    q = summarize(frame([np.nan, 20.0, 21.0, np.nan]), ALL_SPECS["^VIX"], date(2026, 12, 9))
    assert q.n_obs == 4 and q.n_missing == 2
    assert q.first_period == date(2026, 12, 1)
    assert q.last_period == date(2026, 12, 3)  # latest non-missing
    assert q.days_since_last == 6
    assert q.range_check == "PASS" and q.unit_check == "N/A" and q.passed
    assert q.release_available == "無"
    assert any("首筆非缺值" in n for n in q.notes)


def test_range_check_fails_for_nonpositive_vix():
    q = summarize(frame([20.0, -1.0, 0.0]), ALL_SPECS["^VIX"], date(2026, 12, 9))
    assert q.range_check.startswith("FAIL: 2 筆")
    assert not q.passed


def test_unit_check_against_fred_metadata():
    f = make_frame("BAA10Y", "FRED", ["2026-12-01"], [1.8], None, FETCHED_AT)
    assert summarize(f, ALL_SPECS["BAA10Y"], date(2026, 12, 9), source_units="Percent").unit_check == "PASS"
    bad = summarize(f, ALL_SPECS["BAA10Y"], date(2026, 12, 9), source_units="Basis Points")
    assert bad.unit_check.startswith("FAIL") and not bad.passed


def test_release_partial():
    q = summarize(
        frame([1.0, 2.0, 3.0], release=[None, "2026-12-03", "2026-12-04"], sid="^VIX"),
        ALL_SPECS["^VIX"], date(2026, 12, 9),
    )
    assert q.release_available == "部分 (2/3)"
    assert any("2026-12-02" in n for n in q.notes)


def test_render_and_write_log(tmp_path):
    q = summarize(frame([20.0, 21.0]), ALL_SPECS["^VIX"], date(2026, 12, 9))
    text = render_log("2026-12-09_1400", FETCHED_AT, [q], [("OECD_CLI_XYZ", "OECD", "area 'XYZ' not present")], ["note"])
    assert "| ^VIX | YAHOO | 2 |" in text
    assert "OECD_CLI_XYZ" in text and "抓取失敗" in text
    path = write_log(text, tmp_path / "logs", "2026-12-09_1400")
    assert path.name == "fetch_log_2026-12-09_1400.md"
    assert path.read_text(encoding="utf-8") == text


def test_all_specs_have_sane_bounds():
    for spec in ALL_SPECS.values():
        assert spec.min_value < spec.max_value, spec.series_id
    assert ALL_SPECS["BAA10Y"].min_value >= 0 and ALL_SPECS["^VIX"].min_value > 0


@pytest.mark.parametrize("sid", ["HYG_ADJ", "IEF_ADJ"])
def test_adjusted_etf_range_check(sid):
    spec = ALL_SPECS[sid]
    ok = make_frame(sid, "YAHOO", ["2026-12-01", "2026-12-02"], [spec.min_value + 1, spec.max_value - 1], None, FETCHED_AT)
    assert summarize(ok, spec, date(2026, 12, 9)).range_check == "PASS"
    bad = make_frame(sid, "YAHOO", ["2026-12-01", "2026-12-02"], [0.0, -3.0], None, FETCHED_AT)
    assert summarize(bad, spec, date(2026, 12, 9)).range_check.startswith("FAIL: 2 筆")
