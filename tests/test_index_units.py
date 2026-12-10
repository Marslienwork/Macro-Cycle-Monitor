"""Unit check for "Index YYYY=100" series and the base-year notice (no network)."""

import json
from datetime import date

from macro_cycle.base_years import BaseYearRegistry
from macro_cycle.quality import summarize, unit_check
from macro_cycle.schema import make_frame
from macro_cycle.series_specs import ALL_SPECS, INDEX_BASE_UNITS

INDPRO = ALL_SPECS["INDPRO"]


def frame():
    return make_frame("INDPRO", "FRED", ["2026-09-01", "2026-10-01"], [102.7, 102.2], None, "2026-12-10T00:00:00+00:00")


def test_indpro_uses_index_rule():
    assert INDPRO.expected_source_units == INDEX_BASE_UNITS


def test_any_base_year_passes():
    for units in ["Index 2017=100", "Index 2022=100"]:
        assert unit_check(INDPRO, units) == "PASS"
        assert summarize(frame(), INDPRO, date(2026, 12, 10), source_units=units).passed


def test_non_index_units_fail():
    for units in ["Percent", "Index", "Index 2022=1", "index 2022=100", None]:
        assert unit_check(INDPRO, units).startswith("FAIL"), units
    assert not summarize(frame(), INDPRO, date(2026, 12, 10), source_units="Percent").passed


def test_other_specs_still_exact_match():
    assert unit_check(ALL_SPECS["T10Y3M"], "Percent") == "PASS"
    assert unit_check(ALL_SPECS["T10Y3M"], "Index 2022=100").startswith("FAIL")


def test_first_time_no_notice_then_same_base_no_notice(tmp_path):
    path = tmp_path / "index_base_years.json"
    reg = BaseYearRegistry(path)
    assert reg.observe("INDPRO", "Index 2022=100") is None  # no record: first time
    reg.save()
    reg2 = BaseYearRegistry(path)
    assert reg2.observe("INDPRO", "Index 2022=100") is None
    assert json.loads(path.read_text(encoding="utf-8")) == {"INDPRO": "2022"}


def test_base_change_gives_notice_and_still_passes(tmp_path):
    path = tmp_path / "index_base_years.json"
    reg = BaseYearRegistry(path)
    reg.observe("INDPRO", "Index 2017=100")
    reg.save()
    reg2 = BaseYearRegistry(path)
    assert reg2.observe("INDPRO", "Index 2022=100") == "注意：基期由 2017 改為 2022"
    reg2.save()
    assert json.loads(path.read_text(encoding="utf-8")) == {"INDPRO": "2022"}
    assert unit_check(INDPRO, "Index 2022=100") == "PASS"


def test_non_index_units_not_recorded(tmp_path):
    reg = BaseYearRegistry(tmp_path / "b.json")
    reg.observe("INDPRO", "Index 2017=100")
    assert reg.observe("INDPRO", "Percent") is None
    assert reg.record == {"INDPRO": "2017"}
