"""OECD Composite Leading Indicators dataflow via the OECD Data Explorer SDMX API.

- One request covers every requested area and measure (the API allows 60 downloads per hour).
- Responses are cached on disk; a fresh cache is reused instead of calling the API.
  The cache file name encodes the area and measure sets, so changing either never reuses
  an old cache.
- Series: amplitude-adjusted (ADJUSTMENT=AA), OECD-harmonised (METHODOLOGY=H), monthly.
  Measures used: LI (composite leading indicator), BCICP (composite business confidence).
- The API gives no per-observation release date, so `release_date` is NaT.
- An (area, measure) requested but absent from the response is reported as a FetchError;
  no other area, measure or dataset is substituted.
"""

from __future__ import annotations

import io
import time
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import requests

from macro_cycle.schema import FetchError, make_frame

SOURCE = "OECD"
BASE_URL = "https://sdmx.oecd.org/public/rest/data"
DATAFLOW = "OECD.SDD.STES,DSD_STES@DF_CLI,4.1"
KEY_SUFFIX = "...AA...H"  # UNIT_MEASURE.ACTIVITY.ADJUSTMENT.TRANSFORMATION.TIME_HORIZ.METHODOLOGY
DEFAULT_MEASURE = "LI"
DEFAULT_CACHE_MAX_AGE_HOURS = 24.0


@dataclass
class OecdResponse:
    text: str
    from_cache: bool
    cache_path: Path


def build_url(areas: list[str], measures: list[str] = (DEFAULT_MEASURE,)) -> str:
    return f"{BASE_URL}/{DATAFLOW}/{'+'.join(areas)}.M.{'+'.join(measures)}{KEY_SUFFIX}"


def cache_file(cache_dir: Path, areas: list[str], measures: list[str] = (DEFAULT_MEASURE,)) -> Path:
    area_part = "_".join(sorted(areas))
    measures = sorted(set(measures))
    if measures == [DEFAULT_MEASURE]:  # LI-only keeps the original name
        return Path(cache_dir) / f"cli_{area_part}.csv"
    return Path(cache_dir) / f"cli_{'+'.join(measures)}_{area_part}.csv"


def fetch_cli_csv(
    areas: list[str],
    cache_dir: Path,
    max_age_hours: float = DEFAULT_CACHE_MAX_AGE_HOURS,
    session: requests.Session | None = None,
    timeout: float = 120.0,
    measures: list[str] = (DEFAULT_MEASURE,),
) -> OecdResponse:
    path = cache_file(cache_dir, areas, measures)
    if path.exists() and (time.time() - path.stat().st_mtime) < max_age_hours * 3600:
        return OecdResponse(path.read_text(encoding="utf-8"), True, path)

    session = session or requests.Session()
    params = {"dimensionAtObservation": "AllDimensions", "format": "csvfilewithlabels"}
    try:
        resp = session.get(build_url(areas, measures), params=params, timeout=timeout)
    except requests.RequestException as exc:
        raise FetchError(SOURCE, "+".join(areas), f"{type(exc).__name__}: {exc}") from None
    if resp.status_code != 200:
        raise FetchError(SOURCE, "+".join(areas), f"HTTP {resp.status_code}: {resp.text[:200]}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(resp.text, encoding="utf-8")
    return OecdResponse(resp.text, False, path)


def parse_cli_csv(
    text: str, area_to_series: dict[str | tuple[str, str], str], fetched_at: str
) -> tuple[dict[str, pd.DataFrame], dict[str, FetchError]]:
    """Parse SDMX CSV. Returns ({series_id: frame}, {series_id: error}).

    Keys of `area_to_series` are either an area code (measure LI) or an (area, measure) tuple.
    """
    raw = pd.read_csv(io.StringIO(text), dtype=str)
    required = {"REF_AREA", "FREQ", "MEASURE", "ADJUSTMENT", "UNIT_MEASURE", "TIME_PERIOD", "OBS_VALUE"}
    missing_cols = required - set(raw.columns)
    if missing_cols:
        raise FetchError(SOURCE, "*", f"response missing columns: {sorted(missing_cols)}")

    sel = raw[(raw["FREQ"] == "M") & (raw["ADJUSTMENT"] == "AA")]
    if "METHODOLOGY" in sel.columns:
        sel = sel[sel["METHODOLOGY"] == "H"]
    frames: dict[str, pd.DataFrame] = {}
    errors: dict[str, FetchError] = {}
    for key, series_id in area_to_series.items():
        area, measure = (key, DEFAULT_MEASURE) if isinstance(key, str) else key
        part = sel[(sel["REF_AREA"] == area) & (sel["MEASURE"] == measure)]
        if part.empty:
            label = f"area '{area}'" if measure == DEFAULT_MEASURE else f"area '{area}' measure '{measure}'"
            errors[series_id] = FetchError(SOURCE, series_id, f"{label} not present in the CLI response")
            continue
        units = sorted(part["UNIT_MEASURE"].unique())
        if units != ["IX"]:
            errors[series_id] = FetchError(SOURCE, series_id, f"unexpected UNIT_MEASURE {units} (expected ['IX'])")
            continue
        if part["TIME_PERIOD"].duplicated().any():
            errors[series_id] = FetchError(SOURCE, series_id, "duplicate TIME_PERIOD rows (ambiguous series key)")
            continue
        period = pd.to_datetime(part["TIME_PERIOD"], format="%Y-%m")
        value = pd.to_numeric(part["OBS_VALUE"], errors="raise")
        frames[series_id] = make_frame(series_id, SOURCE, period, value, None, fetched_at)
    return frames, errors
