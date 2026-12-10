"""first_seen.csv register tests (filesystem only, no network)."""

import csv

import numpy as np
import pytest

from macro_cycle import first_seen
from macro_cycle.schema import make_frame

T0, T1, T2 = "2026-12-10T07:00:00+00:00", "2026-12-17T07:00:00+00:00", "2027-01-05T07:00:00+00:00"


def frame(sid, periods, values):
    return make_frame(sid, "TEST", periods, values, None, T0)


def read(path):
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.reader(fh))


def test_first_creation_marks_initial_load_and_skips_missing(tmp_path):
    p = tmp_path / "first_seen.csv"
    r = first_seen.update(p, [frame("A", ["2026-09-01", "2026-10-01"], [1.0, 2.0]),
                              frame("B", ["2026-10-01", "2026-11-01"], [np.nan, 3.0])], T0)
    assert r.created and r.added == 3 and r.added_initial == 3 and r.added_new == 0
    assert read(p) == [
        ["series_id", "period", "first_seen_at", "initial_load"],
        ["A", "2026-09-01", T0, "True"],
        ["A", "2026-10-01", T0, "True"],
        ["B", "2026-11-01", T0, "True"],
    ]


def test_rerun_adds_nothing_and_file_is_byte_identical(tmp_path):
    p = tmp_path / "first_seen.csv"
    fr = [frame("A", ["2026-09-01", "2026-10-01"], [1.0, 2.0])]
    first_seen.update(p, fr, T0)
    before = p.read_bytes()
    r = first_seen.update(p, fr, T1)
    assert r.added == 0 and not r.created
    assert p.read_bytes() == before


def test_new_period_appended_false_existing_rows_untouched(tmp_path):
    p = tmp_path / "first_seen.csv"
    first_seen.update(p, [frame("A", ["2026-09-01", "2026-10-01"], [1.0, 2.0])], T0)
    before = p.read_bytes()
    # revised value for an old period and a new period
    r = first_seen.update(p, [frame("A", ["2026-09-01", "2026-10-01", "2026-11-01"], [9.0, 2.0, 3.0])], T1)
    assert r.added == 1 and r.added_new == 1 and r.new_by_series == {"A": 1}
    after = p.read_bytes()
    assert after.startswith(before)  # existing content unchanged, only appended
    assert read(p)[-1] == ["A", "2026-11-01", T1, "False"]
    assert first_seen.update(p, [frame("A", ["2026-11-01"], [3.0])], T2).added == 0
    assert read(p)[-1][2] == T1  # first_seen_at never moves forward


def test_missing_value_later_filled_is_added_then(tmp_path):
    p = tmp_path / "first_seen.csv"
    first_seen.update(p, [frame("A", ["2026-09-01", "2026-10-01"], [1.0, np.nan])], T0)
    r = first_seen.update(p, [frame("A", ["2026-09-01", "2026-10-01"], [1.0, 2.0])], T1)
    assert r.added == 1 and read(p)[-1] == ["A", "2026-10-01", T1, "False"]


def test_series_added_later_is_initial_load(tmp_path):
    p = tmp_path / "first_seen.csv"
    first_seen.update(p, [frame("A", ["2026-09-01"], [1.0])], T0)
    r = first_seen.update(p, [frame("A", ["2026-09-01", "2026-10-01"], [1.0, 2.0]),
                              frame("NEW", ["2000-01-01", "2026-10-01"], [5.0, 6.0])], T1)
    assert r.added_initial == 2 and r.added_new == 1
    rows = read(p)
    assert ["NEW", "2000-01-01", T1, "True"] in rows and ["A", "2026-10-01", T1, "False"] in rows


def test_appends_on_new_line_even_without_trailing_newline(tmp_path):
    p = tmp_path / "first_seen.csv"
    p.write_text("series_id,period,first_seen_at,initial_load\nA,2026-09-01,x,True", encoding="utf-8")
    first_seen.update(p, [frame("A", ["2026-09-01", "2026-10-01"], [1.0, 2.0])], T1)
    assert read(p) == [["series_id", "period", "first_seen_at", "initial_load"],
                       ["A", "2026-09-01", "x", "True"], ["A", "2026-10-01", T1, "False"]]


def test_wrong_header_is_error_and_file_untouched(tmp_path):
    p = tmp_path / "first_seen.csv"
    p.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="expected"):
        first_seen.update(p, [frame("A", ["2026-09-01"], [1.0])], T0)
    assert p.read_text(encoding="utf-8") == "a,b\n1,2\n"
