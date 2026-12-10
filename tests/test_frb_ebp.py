"""Federal Reserve Board EBP CSV fetcher tests with a fixed mock file (no network)."""

from datetime import date
from pathlib import Path

import pytest

from macro_cycle.fetchers import frb_ebp
from macro_cycle.quality import summarize
from macro_cycle.schema import COLUMNS, FetchError
from macro_cycle.series_specs import ALL_SPECS, specs_for

FIX = Path(__file__).parent / "fixtures"
FETCHED_AT = "2026-12-10T02:00:00+00:00"
COLS = {"gz_spread": "GZ_SPREAD", "ebp": "EBP", "est_prob": "EBP_RECESSION_PROB"}


def sample():
    return (FIX / "frb_ebp_sample.csv").read_text(encoding="utf-8")


def test_specs_map_to_file_columns():
    assert {s.key: s.series_id for s in specs_for("FRB")} == COLS


def test_parse_three_series_with_empty_release_date():
    frames, errors = frb_ebp.parse_csv(sample(), COLS, FETCHED_AT)
    assert not errors and set(frames) == set(COLS.values())
    ebp = frames["EBP"]
    assert list(ebp.columns) == COLUMNS
    assert list(ebp["period"].dt.strftime("%Y-%m-%d")) == ["1973-01-01", "1973-02-01", "2026-09-01", "2026-10-01"]
    assert ebp["value"].iloc[0] == pytest.approx(-0.04765868268656903)
    assert frames["GZ_SPREAD"]["value"].iloc[-1] == pytest.approx(1.00456109)
    assert frames["EBP_RECESSION_PROB"]["value"].iloc[-1] == pytest.approx(0.11939311)
    for f in frames.values():
        assert f["release_date"].isna().all() and (f["source"] == "FRB").all()


def test_missing_column_is_explicit_error():
    text = sample().replace("est_prob", "something_else")
    frames, errors = frb_ebp.parse_csv(text, COLS, FETCHED_AT)
    assert "EBP_RECESSION_PROB" in errors and "not in file" in errors["EBP_RECESSION_PROB"].message
    assert "EBP" in frames  # other columns still parsed


def test_non_numeric_column_is_error():
    text = sample().replace("-0.38335712", "abc")  # note: "n/a" would be read as NaN (missing), not an error
    frames, errors = frb_ebp.parse_csv(text, COLS, FETCHED_AT)
    assert "EBP" in errors and "GZ_SPREAD" in frames


def test_missing_date_column_raises():
    with pytest.raises(FetchError, match="no 'date' column"):
        frb_ebp.parse_csv("x,ebp\n1,2\n", COLS, FETCHED_AT)


def test_http_error_raises():
    class R:
        status_code = 503
        text = ""
        headers = {}

    class S:
        def get(self, *a, **k):
            return R()

    with pytest.raises(FetchError, match="HTTP 503"):
        frb_ebp.fetch_csv(session=S())


def test_range_checks():
    frames, _ = frb_ebp.parse_csv(sample(), COLS, FETCHED_AT)
    for sid, f in frames.items():
        assert summarize(f, ALL_SPECS[sid], date(2026, 12, 10)).range_check == "PASS", sid
    bad = frames["EBP_RECESSION_PROB"].assign(value=[0.1, 1.2, 0.5, -0.01])
    assert summarize(bad, ALL_SPECS["EBP_RECESSION_PROB"], date(2026, 12, 10)).range_check.startswith("FAIL: 2 筆")
    bad_spread = frames["GZ_SPREAD"].assign(value=[-0.1, 1.0, 1.0, 1.0])
    assert summarize(bad_spread, ALL_SPECS["GZ_SPREAD"], date(2026, 12, 10)).range_check.startswith("FAIL")


# ---- raw-file vintages ---------------------------------------------------------------

def test_vintage_saved_then_unchanged_then_new(tmp_path):
    d = tmp_path / "ebp_vintages"
    raw = (FIX / "frb_ebp_sample.csv").read_bytes()
    r1 = frb_ebp.save_vintage(raw, d, "2026-12-10", "1016")
    assert r1.status == "saved" and r1.path.name == "ebp_2026-12-10.csv" and r1.path.read_bytes() == raw
    r2 = frb_ebp.save_vintage(raw, d, "2027-01-08", "0900")
    assert r2.status == "unchanged" and r2.path == r1.path
    assert sorted(p.name for p in d.iterdir()) == ["ebp_2026-12-10.csv"]
    changed = raw + b"2026-11-01,1.1,-0.2,0.12\n"
    r3 = frb_ebp.save_vintage(changed, d, "2027-01-08", "0900")
    assert r3.status == "saved" and r3.path.name == "ebp_2027-01-08.csv"
    assert frb_ebp.latest_vintage(d) == r3.path


def test_vintage_same_day_different_content_not_overwritten(tmp_path):
    d = tmp_path / "v"
    frb_ebp.save_vintage(b"a\n", d, "2026-12-10", "0900")
    r = frb_ebp.save_vintage(b"b\n", d, "2026-12-10", "1500")
    assert r.path.name == "ebp_2026-12-10_1500.csv"
    assert (d / "ebp_2026-12-10.csv").read_bytes() == b"a\n"
    assert frb_ebp.latest_vintage(d) == r.path


def test_fetch_keeps_raw_bytes():
    class R:
        status_code = 200
        content = b"date,ebp\n"
        text = "date,ebp\n"
        headers = {"Last-Modified": "x"}

    class S:
        def get(self, *a, **k):
            return R()

    assert frb_ebp.fetch_csv(session=S()).content == b"date,ebp\n"
