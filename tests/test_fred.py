"""FRED fetcher parsing tests with fixed mock responses (no network)."""

import json
from pathlib import Path

import pandas as pd
import pytest
import requests

from macro_cycle.fetchers import fred
from macro_cycle.schema import COLUMNS, FetchError

FIX = Path(__file__).parent / "fixtures"
FETCHED_AT = "2026-12-09T06:00:00+00:00"


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        return self._payload


class FakeSession:
    """Routes requests by endpoint; records params; never touches the network."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params or {})))
        endpoint = url.split("/fred/", 1)[1]
        if endpoint == "series/observations" and params.get("output_type") == 4:
            endpoint = "initial"
        route = self.routes[endpoint]
        return route(params) if callable(route) else route


def test_parse_observations_missing_dot_is_nan_and_not_filled():
    df = fred.parse_observations(load("fred_observations_icsa.json")["observations"])
    assert list(df["period"].dt.strftime("%Y-%m-%d")) == [
        "2009-05-23", "2009-05-30", "2009-06-06", "2009-06-13", "2009-06-20",
    ]
    assert df["value"].isna().tolist() == [True, False, False, True, False]
    # leading missing value is not back-filled, interior missing is not forward-filled
    assert pd.isna(df["value"].iloc[0]) and pd.isna(df["value"].iloc[3])


def test_vintage_windows_respect_cap():
    vintages = [f"2000-01-{d:02d}" for d in range(1, 6)]
    assert fred.vintage_windows(vintages, size=2) == [
        ("2000-01-01", "2000-01-02"), ("2000-01-03", "2000-01-04"), ("2000-01-05", "2000-01-05"),
    ]
    assert fred.vintage_windows([], size=2) == []


def test_parse_initial_release_keeps_earliest_across_chunks():
    chunk1 = [{"date": "2020-01-01", "realtime_start": "2020-02-07"}]
    chunk2 = [
        {"date": "2020-01-01", "realtime_start": "2021-01-01"},  # clipped to window start
        {"date": "2020-02-01", "realtime_start": "2020-03-06"},
    ]
    rel = fred.parse_initial_release([chunk1, chunk2])
    assert rel[pd.Timestamp("2020-01-01")] == pd.Timestamp("2020-02-07")
    assert rel[pd.Timestamp("2020-02-01")] == pd.Timestamp("2020-03-06")


def test_build_frame_schema_and_release_dates():
    obs = load("fred_observations_icsa.json")["observations"]
    release = fred.parse_initial_release([load("fred_initial_release_icsa.json")["observations"]])
    df = fred.build_frame("ICSA", obs, release, FETCHED_AT)
    assert list(df.columns) == COLUMNS
    assert (df["source"] == "FRED").all() and (df["series_id"] == "ICSA").all()
    rel = dict(zip(df["period"].dt.strftime("%Y-%m-%d"), df["release_date"]))
    assert pd.isna(rel["2009-05-23"])  # released before ALFRED tracking -> unknown
    assert rel["2009-05-30"] == pd.Timestamp("2009-06-04")
    assert rel["2009-06-20"] == pd.Timestamp("2009-06-25")
    assert df["value"].iloc[-1] == 612000.0  # value is latest vintage, not initial release


def test_fetch_series_end_to_end_with_fake_session():
    session = FakeSession({
        "series": FakeResponse(load("fred_series_icsa.json")),
        "series/observations": FakeResponse(load("fred_observations_icsa.json")),
        "series/vintagedates": FakeResponse({"count": 3, "vintage_dates": ["2009-06-04", "2009-06-11", "2009-06-25"]}),
        "initial": FakeResponse(load("fred_initial_release_icsa.json")),
    })
    client = fred.FredClient("SECRETKEY123", session=session)
    frame, meta, info = fred.fetch_series(client, "ICSA", FETCHED_AT)
    assert meta.units == "Number" and meta.frequency == "W"
    assert info == {"vintage_count": 3, "first_vintage": "2009-06-04", "release_requests": 1}
    assert len(frame) == 5
    assert all(p["file_type"] == "json" for _, p in session.calls)


def test_api_error_raises_fetcherror_with_message_and_no_key():
    session = FakeSession({"series": FakeResponse(load("fred_error_400.json"), status=400)})
    client = fred.FredClient("SECRETKEY123", session=session)
    with pytest.raises(FetchError) as exc:
        client.series_meta("NOPE")
    assert "does not exist" in str(exc.value)
    assert "SECRETKEY123" not in str(exc.value)


def test_network_error_message_redacts_key():
    def boom(params):
        raise requests.ConnectionError(f"failed url ...?api_key={params['api_key']}")

    client = fred.FredClient("SECRETKEY123", session=FakeSession({"series": boom}))
    with pytest.raises(FetchError) as exc:
        client.series_meta("ICSA")
    assert "SECRETKEY123" not in str(exc.value)
    assert "ConnectionError" in str(exc.value)


def test_missing_api_key_raises():
    with pytest.raises(FetchError):
        fred.FredClient("")


def test_observation_count_mismatch_raises():
    payload = load("fred_observations_icsa.json")
    payload["count"] = 99
    client = fred.FredClient("K", session=FakeSession({"series/observations": FakeResponse(payload)}))
    with pytest.raises(FetchError, match="count"):
        client.observations("ICSA")


@pytest.mark.parametrize(
    "sid, fixture_tag, last_release",
    [("NOCDFSA066MSFRBPHI", "phi", "2026-11-20"), ("NOCDISA066MSFRBNY", "ny", "2026-11-16")],
)
def test_regional_fed_new_orders_parse_with_mock(sid, fixture_tag, last_release):
    rel = load(f"fred_initial_release_{fixture_tag}.json")
    session = FakeSession({
        "series": FakeResponse(load(f"fred_series_{fixture_tag}.json")),
        "series/observations": FakeResponse(load(f"fred_observations_{fixture_tag}.json")),
        "series/vintagedates": FakeResponse({"count": 3, "vintage_dates": [o["realtime_start"] for o in rel["observations"]]}),
        "initial": FakeResponse(rel),
    })
    frame, meta, info = fred.fetch_series(fred.FredClient("K", session=session), sid, FETCHED_AT)
    assert meta.units == "Index"
    assert list(frame["value"]) == [-11.6, 4.2, -1.9]  # negative values are valid (diffusion index)
    assert frame["release_date"].iloc[-1] == pd.Timestamp(last_release)
    assert (frame["series_id"] == sid).all()


def test_regional_fed_specs():
    from datetime import date

    from macro_cycle.quality import summarize
    from macro_cycle.schema import make_frame
    from macro_cycle.series_specs import ALL_SPECS

    for sid in ["NOCDFSA066MSFRBPHI", "NOCDISA066MSFRBNY"]:
        spec = ALL_SPECS[sid]
        assert spec.source == "FRED" and (spec.min_value, spec.max_value) == (-100.0, 100.0)
        assert spec.expected_source_units == "Index"
        ok = make_frame(sid, "FRED", ["2026-10-01", "2026-11-01"], [-55.0, 48.3], None, FETCHED_AT)
        assert summarize(ok, spec, date(2026, 12, 10), source_units="Index").passed
        bad = make_frame(sid, "FRED", ["2026-11-01"], [120.0], None, FETCHED_AT)
        assert summarize(bad, spec, date(2026, 12, 10), source_units="Index").range_check.startswith("FAIL")
