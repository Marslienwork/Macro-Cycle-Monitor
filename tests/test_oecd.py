"""OECD CLI fetcher tests with a fixed mock SDMX CSV (no network)."""

import os
import time
from pathlib import Path

import pandas as pd
import pytest

from macro_cycle.fetchers import oecd
from macro_cycle.schema import COLUMNS, FetchError
from macro_cycle.series_specs import specs_for

FIX = Path(__file__).parent / "fixtures"
FETCHED_AT = "2026-12-09T06:00:00+00:00"
AREAS = {"USA": "OECD_CLI_USA", "CHN": "OECD_CLI_CHN", "G7": "OECD_CLI_G7"}


def sample_text():
    return (FIX / "oecd_cli_sample.csv").read_text(encoding="utf-8")


def test_configured_areas_are_usa_chn_g7():
    assert {s.source_key: s.series_id for s in specs_for("OECD")} == AREAS


def test_build_url_queries_all_areas_in_one_request():
    url = oecd.build_url(list(AREAS))
    assert url.endswith("/OECD.SDD.STES,DSD_STES@DF_CLI,4.1/USA+CHN+G7.M.LI...AA...H")


def test_cache_name_depends_on_area_set(tmp_path):
    assert oecd.cache_file(tmp_path, ["USA", "CHN", "G7"]).name == "cli_CHN_G7_USA.csv"
    assert oecd.cache_file(tmp_path, ["USA", "CHN", "G7"]) != oecd.cache_file(tmp_path, ["USA", "CHN", "G7", "OECD"])


def test_parse_frames_sorted_with_missing_kept():
    frames, errors = oecd.parse_cli_csv(sample_text(), AREAS, FETCHED_AT)
    usa = frames["OECD_CLI_USA"]
    assert list(usa.columns) == COLUMNS
    assert list(usa["period"].dt.strftime("%Y-%m-%d")) == ["2026-09-01", "2026-10-01", "2026-11-01"]
    assert usa["value"].iloc[0] == pytest.approx(99.35)
    assert pd.isna(usa["value"].iloc[2])  # missing kept, not filled
    assert usa["release_date"].isna().all()
    assert (usa["source"] == "OECD").all()
    assert set(frames) == {"OECD_CLI_USA", "OECD_CLI_CHN", "OECD_CLI_G7"}


def test_absent_area_is_explicit_error_not_substituted():
    frames, errors = oecd.parse_cli_csv(sample_text(), {**AREAS, "OECD": "OECD_CLI_OECD"}, FETCHED_AT)
    assert "OECD_CLI_OECD" not in frames
    assert isinstance(errors["OECD_CLI_OECD"], FetchError)
    assert "not present" in errors["OECD_CLI_OECD"].message
    assert set(frames) == {"OECD_CLI_USA", "OECD_CLI_CHN", "OECD_CLI_G7"}


def test_missing_columns_raise():
    with pytest.raises(FetchError, match="missing columns"):
        oecd.parse_cli_csv("A,B\n1,2\n", AREAS, FETCHED_AT)


def test_duplicate_periods_rejected():
    text = sample_text()
    lines = text.splitlines()
    dup = "\n".join(lines + [lines[1]]) + "\n"
    frames, errors = oecd.parse_cli_csv(dup, AREAS, FETCHED_AT)
    assert "OECD_CLI_USA" in errors and "duplicate" in errors["OECD_CLI_USA"].message


class _NoNetworkSession:
    def get(self, *a, **k):
        raise AssertionError("network must not be called when cache is fresh")


def test_fresh_cache_is_used_without_request(tmp_path):
    path = oecd.cache_file(tmp_path, list(AREAS))
    path.write_text(sample_text(), encoding="utf-8")
    resp = oecd.fetch_cli_csv(list(AREAS), tmp_path, session=_NoNetworkSession())
    assert resp.from_cache and resp.text == sample_text()


def test_stale_cache_triggers_request_and_http_error_raises(tmp_path):
    path = oecd.cache_file(tmp_path, list(AREAS))
    path.write_text("old", encoding="utf-8")
    old = time.time() - 48 * 3600
    os.utime(path, (old, old))

    class R:
        status_code = 429
        text = "Too Many Requests"

    class S:
        def get(self, *a, **k):
            return R()

    with pytest.raises(FetchError, match="HTTP 429"):
        oecd.fetch_cli_csv(list(AREAS), tmp_path, session=S())
    assert path.read_text(encoding="utf-8") == "old"  # stale cache not silently used
