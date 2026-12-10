"""Base-year record for index series whose units are "Index YYYY=100" (e.g. FRED INDPRO).

The last seen base year per series is kept in data/index_base_years.json (not versioned).
A change of base year is reported as a notice ("注意：基期由 X 改為 Y"), never as a failure.
No record for a series means first time: no notice.
"""

from __future__ import annotations

import json
from pathlib import Path

from macro_cycle.quality import INDEX_BASE_RE


class BaseYearRegistry:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.record: dict[str, str] = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def observe(self, series_id: str, source_units: str | None) -> str | None:
        """Record the base year in source_units; return a notice if it differs from the last record."""
        m = INDEX_BASE_RE.match(source_units or "")
        if not m:
            return None  # not an index unit: the unit check reports it; nothing recorded
        year = m.group(1)
        prev = self.record.get(series_id)
        self.record[series_id] = year
        if prev is not None and prev != year:
            return f"注意：基期由 {prev} 改為 {year}"
        return None

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.record, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
