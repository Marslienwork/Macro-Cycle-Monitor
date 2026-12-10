"""Raw-content archive tests (filesystem only, no network)."""

import hashlib

import pandas as pd
import pytest

from macro_cycle import vintages
from macro_cycle.fetchers import yahoo


def test_saved_then_unchanged_then_new(tmp_path):
    d = tmp_path / "frb"
    r1 = vintages.save(b"a,b\n1,2\n", d, "ebp", "csv", "2026-12-10", "1016")
    assert r1.status == "saved" and r1.path.name == "ebp_2026-12-10.csv"
    assert r1.sha256 == hashlib.sha256(b"a,b\n1,2\n").hexdigest()
    r2 = vintages.save(b"a,b\n1,2\n", d, "ebp", "csv", "2027-01-08", "0900")
    assert r2.status == "unchanged" and r2.path == r1.path
    assert [p.name for p in d.iterdir()] == ["ebp_2026-12-10.csv"]
    r3 = vintages.save(b"a,b\n1,3\n", d, "ebp", "csv", "2027-01-08", "0900")
    assert r3.status == "saved" and r3.path.name == "ebp_2027-01-08.csv"
    assert vintages.latest(d, "ebp", "csv") == r3.path
    assert r1.path.read_bytes() == b"a,b\n1,2\n"  # earlier file untouched


def test_same_day_change_gets_time_suffix_not_overwrite(tmp_path):
    vintages.save(b"x", tmp_path, "b", "csv", "2026-12-10", "0900")
    r = vintages.save(b"y", tmp_path, "b", "csv", "2026-12-10", "1500")
    assert r.path.name == "b_2026-12-10_1500.csv"
    assert (tmp_path / "b_2026-12-10.csv").read_bytes() == b"x"
    assert vintages.latest(tmp_path, "b", "csv") == r.path
    assert vintages.save(b"y", tmp_path, "b", "csv", "2026-12-10", "1600").status == "unchanged"


def test_stems_do_not_collide(tmp_path):
    vintages.save(b"1", tmp_path, "HYG", "csv", "2026-12-10", "0900")
    # a different stem sharing a prefix is not treated as the latest 'HYG' file
    vintages.save(b"2", tmp_path, "HYG_X", "csv", "2026-12-11", "0900")
    assert vintages.latest(tmp_path, "HYG", "csv").name == "HYG_2026-12-10.csv"
    assert vintages.save(b"1", tmp_path, "HYG", "csv", "2026-12-12", "0900").status == "unchanged"


@pytest.mark.parametrize("raw, safe", [("^GSPC", "_GSPC"), ("GC=F", "GC_F"), ("DX-Y.NYB", "DX-Y.NYB"), ("HYG", "HYG")])
def test_safe_stem(raw, safe):
    assert vintages.safe_stem(raw) == safe


def test_copy_legacy_keeps_old_files(tmp_path):
    old, new = tmp_path / "ebp_vintages", tmp_path / "vintages" / "frb"
    old.mkdir()
    (old / "ebp_2026-12-10.csv").write_bytes(b"old")
    assert vintages.copy_legacy(old, new) == ["ebp_2026-12-10.csv"]
    assert (old / "ebp_2026-12-10.csv").read_bytes() == b"old"  # not deleted
    assert (new / "ebp_2026-12-10.csv").read_bytes() == b"old"
    assert vintages.copy_legacy(old, new) == []  # idempotent
    assert vintages.save(b"old", new, "ebp", "csv", "2026-12-11", "0900").status == "unchanged"


def test_copy_legacy_clash_is_error(tmp_path):
    old, new = tmp_path / "o", tmp_path / "n"
    old.mkdir(), new.mkdir()
    (old / "f.csv").write_bytes(b"1")
    (new / "f.csv").write_bytes(b"2")
    with pytest.raises(RuntimeError, match="clash"):
        vintages.copy_legacy(old, new)
    assert (new / "f.csv").read_bytes() == b"2"


def test_copy_legacy_missing_dir(tmp_path):
    assert vintages.copy_legacy(tmp_path / "none", tmp_path / "n") == []


def test_yahoo_table_csv_is_deterministic():
    idx = pd.DatetimeIndex(["2026-12-08", "2026-12-09"], tz="America/New_York", name="Date")
    hist = pd.DataFrame({"Close": [1.5, 2.25], "Adj Close": [1.4, 2.2], "Volume": [10, 20]}, index=idx)
    a, b = yahoo.history_to_csv_bytes(hist), yahoo.history_to_csv_bytes(hist.copy())
    assert a == b and a.startswith(b"Date,Close,Adj Close,Volume\n") and b"\r" not in a
