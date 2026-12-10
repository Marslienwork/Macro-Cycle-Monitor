"""Data-quality summary and the per-run markdown log (data/logs/fetch_log_<YYYY-MM-DD_HHMM>.md).

Only describes the fetched data: counts, date range, missing values, staleness,
release-date availability, unit and range checks. No transformations.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

from macro_cycle.series_specs import INDEX_BASE_UNITS, SeriesSpec

INDEX_BASE_RE = re.compile(r"^Index (\d{4})=100$")


@dataclass
class SeriesQuality:
    series_id: str
    source: str
    n_obs: int
    first_period: date | None
    last_period: date | None
    n_missing: int
    days_since_last: int | None
    release_available: str  # "全部" | "部分 (k/n)" | "無"
    range_check: str  # "PASS" | "FAIL: ..."
    unit_check: str  # "PASS" | "FAIL: ..." | "N/A"
    notes: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.range_check == "PASS" and self.unit_check in ("PASS", "N/A")


def range_check(values: pd.Series, spec: SeriesSpec) -> str:
    v = values.dropna()
    if v.empty:
        return "FAIL: no non-missing values"
    bad = v[(v < spec.min_value) | (v > spec.max_value)]
    if bad.empty:
        return "PASS"
    return (
        f"FAIL: {len(bad)} 筆超出 [{spec.min_value:g}, {spec.max_value:g}] "
        f"(min={v.min():g}, max={v.max():g})"
    )


def unit_check(spec: SeriesSpec, source_units: str | None) -> str:
    if spec.expected_source_units is None:
        return "N/A"
    if spec.expected_source_units == INDEX_BASE_UNITS:
        if source_units is not None and INDEX_BASE_RE.match(source_units):
            return "PASS"
        return f"FAIL: source units '{source_units}' do not match ^Index \\d{{4}}=100$"
    if source_units == spec.expected_source_units:
        return "PASS"
    return f"FAIL: source units '{source_units}' != expected '{spec.expected_source_units}'"


def release_availability(release: pd.Series) -> str:
    n = len(release)
    k = int(release.notna().sum())
    if n == 0 or k == 0:
        return "無"
    if k == n:
        return "全部"
    return f"部分 ({k}/{n})"


def summarize(frame: pd.DataFrame, spec: SeriesSpec, today: date, source_units: str | None = None) -> SeriesQuality:
    values = frame["value"]
    periods = frame["period"]
    non_missing = frame.loc[values.notna(), "period"]
    last = non_missing.max() if not non_missing.empty else None
    first = periods.min() if not periods.empty else None
    q = SeriesQuality(
        series_id=spec.series_id,
        source=spec.source,
        n_obs=len(frame),
        first_period=first.date() if first is not None else None,
        last_period=last.date() if last is not None else None,
        n_missing=int(values.isna().sum()),
        days_since_last=(today - last.date()).days if last is not None else None,
        release_available=release_availability(frame["release_date"]),
        range_check=range_check(values, spec),
        unit_check=unit_check(spec, source_units),
    )
    first_valid = non_missing.min() if not non_missing.empty else None
    if first_valid is not None and first is not None and first_valid > first:
        q.notes.append(f"首筆非缺值日期 {first_valid.date()}（較首筆期間晚）")
    if q.release_available.startswith("部分"):
        first_rel = frame.loc[frame["release_date"].notna(), "period"].min()
        q.notes.append(f"release_date 自期間 {first_rel.date()} 起可得")
    return q


def _fmt(x) -> str:
    return "—" if x is None else str(x)


def render_log(
    run_label: str,
    fetched_at: str,
    results: list[SeriesQuality],
    errors: list[tuple[str, str, str]],
    run_notes: list[str],
    series_notes: dict[str, list[str]] | None = None,
) -> str:
    series_notes = series_notes or {}
    lines = [
        f"# 資料品質日誌 {run_label}",
        "",
        f"- 抓取時間（UTC）：{fetched_at}",
        f"- 成功序列：{len(results)}；失敗序列：{len(errors)}；"
        f"檢查未通過：{sum(1 for r in results if not r.passed)}",
        "- 缺值不做任何填補（無 bfill、無 ffill）；缺值數為來源本身標示缺值的筆數。",
        "- 「最新期間距今天數」＝執行日 − 最新非缺值觀測的資料所屬期間（月頻以每月 1 日為期間）。",
        "",
        "## 逐序列摘要",
        "",
        "| 序列 | 來源 | 筆數 | 最早期間 | 最新期間 | 缺值數 | 最新期間距今天數 | release_date | 單位檢查 | 範圍檢查 |",
        "|---|---|---:|---|---|---:|---:|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.series_id} | {r.source} | {r.n_obs} | {_fmt(r.first_period)} | {_fmt(r.last_period)} | "
            f"{r.n_missing} | {_fmt(r.days_since_last)} | {r.release_available} | {r.unit_check} | {r.range_check} |"
        )
    lines += ["", "## 抓取失敗", ""]
    if errors:
        lines += ["| 序列 | 來源 | 錯誤 |", "|---|---|---|"]
        lines += [f"| {sid} | {src} | {msg} |" for sid, src, msg in errors]
    else:
        lines.append("無")
    lines += ["", "## 序列備註", ""]
    any_note = False
    for r in results:
        notes = r.notes + series_notes.get(r.series_id, [])
        if notes:
            any_note = True
            lines.append(f"- **{r.series_id}**：" + "；".join(notes))
    if not any_note:
        lines.append("無")
    lines += ["", "## 執行備註", ""]
    lines += [f"- {n}" for n in run_notes] if run_notes else ["無"]
    lines.append("")
    return "\n".join(lines)


def write_log(text: str, log_dir: Path, run_label: str) -> Path:
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / f"fetch_log_{run_label}.md"
    path.write_text(text, encoding="utf-8")
    return path
