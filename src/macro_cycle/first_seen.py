"""Register of the first time each (series_id, period) was seen with a value: data/first_seen.csv.

Columns: series_id, period (YYYY-MM-DD), first_seen_at (UTC ISO timestamp of the fetch),
initial_load (True/False).

- Append-only: each run adds rows only for (series_id, period) pairs not yet in the file.
  Existing rows are never rewritten, modified or deleted (new rows are appended to the file).
- Only periods with a non-missing value count as "seen".
- initial_load=True marks rows recorded when a series enters the register for the first time
  (all of its history at that moment). Those dates are NOT real release observations and must
  be excluded when calibrating release lags. Later rows for that series get initial_load=False.
  This applies when the file is first created and also to any series added in a later round.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

FIELDS = ["series_id", "period", "first_seen_at", "initial_load"]


@dataclass
class FirstSeenResult:
    created: bool
    added: int
    added_initial: int
    added_new: int
    new_by_series: dict[str, int]  # series_id -> rows added with initial_load=False


def _existing(path: Path) -> tuple[set[tuple[str, str]], set[str]]:
    keys: set[tuple[str, str]] = set()
    series: set[str] = set()
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != FIELDS:
            raise ValueError(f"{path} has columns {reader.fieldnames}, expected {FIELDS}")
        for row in reader:
            keys.add((row["series_id"], row["period"]))
            series.add(row["series_id"])
    return keys, series


def update(path: Path, frames: list[pd.DataFrame], seen_at: str) -> FirstSeenResult:
    path = Path(path)
    created = not path.exists()
    keys, known_series = (set(), set()) if created else _existing(path)

    rows: list[list[str]] = []
    n_initial = 0
    new_by_series: dict[str, int] = {}
    for frame in frames:
        part = frame.loc[frame["value"].notna(), ["series_id", "period"]]
        for sid, period in zip(part["series_id"], pd.to_datetime(part["period"]).dt.strftime("%Y-%m-%d")):
            if (sid, period) in keys:
                continue
            keys.add((sid, period))
            initial = sid not in known_series
            rows.append([sid, period, seen_at, "True" if initial else "False"])
            if initial:
                n_initial += 1
            else:
                new_by_series[sid] = new_by_series.get(sid, 0) + 1

    if created or rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not created:
            with path.open("rb") as fh:  # make sure appended rows start on a new line
                fh.seek(0, 2)
                if fh.tell() > 0:
                    fh.seek(-1, 2)
                    needs_newline = fh.read(1) != b"\n"
                else:
                    needs_newline = False
        with path.open("a", newline="", encoding="utf-8") as fh:
            if not created and needs_newline:
                fh.write("\n")
            w = csv.writer(fh, lineterminator="\n")
            if created:
                w.writerow(FIELDS)
            w.writerows(rows)
    return FirstSeenResult(created, len(rows), n_initial, len(rows) - n_initial, new_by_series)
