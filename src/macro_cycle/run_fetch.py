"""Run every fetcher, save raw long-format data under data/, write the data-quality log.

Usage:  python -m macro_cycle.run_fetch [--repo-root PATH]

Each series is fetched independently. A failure is recorded in the log and the run
continues with the next series; no alternative source is ever substituted.
Exit code: 0 if every series was fetched and passed its checks, 1 otherwise.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from dotenv import dotenv_values

from macro_cycle import first_seen, source_config, vintages
from macro_cycle.base_years import BaseYearRegistry
from macro_cycle.fetchers import frb_ebp, fred, moea, ndc, oecd, worldbank, yahoo
from macro_cycle.quality import SeriesQuality, render_log, summarize, write_log
from macro_cycle.schema import COLUMNS, FetchError
from macro_cycle.series_specs import INDEX_BASE_UNITS, specs_for


def _now() -> tuple[datetime, str, str]:
    now_local = datetime.now().astimezone()
    fetched_at = now_local.astimezone(timezone.utc).isoformat(timespec="seconds")
    return now_local, fetched_at, now_local.strftime("%Y-%m-%d_%H%M")


def run(repo_root: Path) -> int:
    now_local, fetched_at, run_label = _now()
    today = now_local.date()
    data_dir = repo_root / "data"
    raw_dir = data_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    results: list[SeriesQuality] = []
    errors: list[tuple[str, str, str]] = []
    series_notes: dict[str, list[str]] = {}
    run_notes: list[str] = []
    frames: dict[str, list[pd.DataFrame]] = {"FRED": [], "OECD": [], "FRB": [], "MOEA": [], "NDC": [], "WB": [], "YAHOO": []}

    def record_error(err: FetchError) -> None:
        errors.append((err.series_id, err.source, err.message))
        print(f"ERROR {err}", file=sys.stderr)

    # Raw-content archive for non-FRED sources: data/raw/vintages/<source>/
    vintage_root = raw_dir / "vintages"
    vintage_notes: list[str] = []
    download_date, time_label = now_local.strftime("%Y-%m-%d"), now_local.strftime("%H%M")

    def archive(source_dir: str, stem: str, ext: str, content: bytes, same=None) -> None:
        r = vintages.save(content, vintage_root / source_dir, stem, ext, download_date, time_label, same=same)
        rel = r.path.relative_to(repo_root).as_posix()
        if r.status == "saved":
            vintage_notes.append(f"{source_dir}/{stem}：已另存 {rel}（sha256 {r.sha256[:12]}…）")
        elif r.by_content:
            vintage_notes.append(
                f"{source_dir}/{stem}：未變更（內容比對：與最近一份 {rel} 的 OHLC、Volume 完全相同，"
                f"Adj Close 相對差異 ≤ {yahoo.ADJ_CLOSE_RTOL:g}；位元組不同，未另存）"
            )
        else:
            vintage_notes.append(f"{source_dir}/{stem}：未變更（與最近一份 {rel} 相同，sha256 {r.sha256[:12]}…）")

    # ---- A. FRED ------------------------------------------------------------------
    base_years = BaseYearRegistry(data_dir / "index_base_years.json")
    api_key = (dotenv_values(repo_root / ".env").get("FRED_API_KEY") or "").strip()
    try:
        client = fred.FredClient(api_key)
    except FetchError as err:
        client = None
        for spec in specs_for("FRED"):
            record_error(FetchError("FRED", spec.series_id, err.message))
    if client is not None:
        for spec in specs_for("FRED"):
            try:
                frame, meta, info = fred.fetch_series(client, spec.series_id, fetched_at)
            except FetchError as err:
                record_error(err)
                continue
            frames["FRED"].append(frame)
            results.append(summarize(frame, spec, today, source_units=meta.units))
            if spec.expected_source_units == INDEX_BASE_UNITS:
                notice = base_years.observe(spec.series_id, meta.units)
                if notice:
                    series_notes.setdefault(spec.series_id, []).append(notice)
                    run_notes.append(f"{spec.series_id} {notice}（單位「{meta.units}」，不判定為失敗）")
                    print(f"note {spec.series_id}: {notice}")
            series_notes.setdefault(spec.series_id, []).append(
                f"FRED 頻率 {meta.frequency}、單位「{meta.units}」、last_updated {meta.last_updated}、"
                f"ALFRED vintage {info['vintage_count']} 個（最早 {info['first_vintage']}，"
                f"initial-release 查詢 {info['release_requests']} 次）"
            )
            print(f"ok   FRED  {spec.series_id}: {len(frame)} rows")

    base_years.save()

    # ---- B. OECD CLI dataflow (single request for all areas and measures, cached) -----
    oecd_specs = specs_for("OECD")
    area_map = {(s.source_key, s.oecd_measure or oecd.DEFAULT_MEASURE): s.series_id for s in oecd_specs}
    oecd_areas = sorted({a for a, _ in area_map})
    oecd_measures = sorted({m for _, m in area_map})
    try:
        resp = oecd.fetch_cli_csv(oecd_areas, cache_dir=data_dir / "cache" / "oecd", measures=oecd_measures)
        run_notes.append(
            f"OECD：{'使用本機快取' if resp.from_cache else '呼叫 API 1 次'}（{resp.cache_path.relative_to(repo_root).as_posix()}）"
        )
        # newline-normalised so the API path and the cache path give identical bytes
        archive("oecd", resp.cache_path.stem, "csv", resp.text.replace("\r\n", "\n").encode("utf-8"))
        oecd_frames, oecd_errors = oecd.parse_cli_csv(resp.text, area_map, fetched_at)
    except FetchError as err:
        oecd_frames, oecd_errors = {}, {s.series_id: FetchError("OECD", s.series_id, err.message) for s in oecd_specs}
    for spec in oecd_specs:
        if spec.series_id in oecd_errors:
            record_error(oecd_errors[spec.series_id])
            continue
        frame = oecd_frames[spec.series_id]
        frames["OECD"].append(frame)
        results.append(summarize(frame, spec, today))
        print(f"ok   OECD  {spec.series_id}: {len(frame)} rows")

    # ---- B2. Federal Reserve Board EBP CSV (single request) -------------------------
    frb_specs = specs_for("FRB")
    col_map = {s.key: s.series_id for s in frb_specs}
    try:
        ebp_resp = frb_ebp.fetch_csv()
        # 1D-2 stored EBP files in data/raw/ebp_vintages/; copy them into the new layout first
        # (old files are left in place, never deleted).
        legacy = vintages.copy_legacy(raw_dir / "ebp_vintages", vintage_root / "frb")
        if legacy:
            run_notes.append(f"EBP 舊原始檔已複製到 data/raw/vintages/frb/（舊位置 data/raw/ebp_vintages/ 保留未刪）：{'、'.join(legacy)}")
        archive("frb", "ebp", "csv", ebp_resp.content)
        frb_frames, frb_errors = frb_ebp.parse_csv(ebp_resp.text, col_map, fetched_at)
        run_notes.append(
            f"FRB（EBP）：呼叫 1 次（{frb_ebp.CSV_URL}），檔案 Last-Modified {ebp_resp.last_modified}；"
            "來源未提供發布日，release_date 留空；來源說明整段 EBP 歷史每月可能修正；"
            "單位來源未標示，依數值推定 GZ_SPREAD／EBP 為百分點、EBP_RECESSION_PROB 為 0–1 機率（未來 12 個月）。"
        )
    except FetchError as err:
        frb_frames, frb_errors = {}, {s.series_id: FetchError("FRB", s.series_id, err.message) for s in frb_specs}
    for spec in frb_specs:
        if spec.series_id in frb_errors:
            record_error(frb_errors[spec.series_id])
            continue
        frame = frb_frames[spec.series_id]
        frames["FRB"].append(frame)
        results.append(summarize(frame, spec, today))
        print(f"ok   FRB   {spec.series_id}: {len(frame)} rows")

    # ---- B3. Taiwan MOEA export orders (single slow request, 1 retry) -----------------
    moea_specs = specs_for("MOEA")
    item_map = {s.key: s.series_id for s in moea_specs}
    try:
        moea_resp = moea.fetch_csv()
        archive("moea", "b", "csv", moea_resp.content)
        moea_frames, moea_errors, moea_items = moea.parse_csv(moea_resp.text, item_map, fetched_at)
        run_notes.append(
            f"MOEA（外銷訂單）：{moea.CSV_URL}，嘗試 {moea_resp.attempts} 次（逾時 {moea.TIMEOUT_SECONDS:.0f} 秒、最多重試 {moea.MAX_RETRIES} 次），"
            f"Last-Modified {moea_resp.last_modified}；檔案中的統計項目：{'、'.join(moea_items)}；本輪只保存 {'、'.join(item_map)}（百萬美元）；"
            "來源未提供發布日，release_date 留空。"
        )
    except FetchError as err:
        moea_frames, moea_errors = {}, {s.series_id: FetchError("MOEA", s.series_id, err.message) for s in moea_specs}
    for spec in moea_specs:
        if spec.series_id in moea_errors:
            record_error(moea_errors[spec.series_id])
            continue
        frame = moea_frames[spec.series_id]
        frames["MOEA"].append(frame)
        results.append(summarize(frame, spec, today))
        print(f"ok   MOEA  {spec.series_id}: {len(frame)} rows")

    # ---- B4. Taiwan NDC monitoring indicator (URL resolved via data.gov.tw API) -------
    ndc_specs = specs_for("NDC")
    ndc_map = {s.key: s.series_id for s in ndc_specs}
    try:
        ndc_resp = ndc.fetch_zip()
        archive("ndc", "dataset6099", "zip", ndc_resp.content)
        ndc_frames, ndc_errors = ndc.parse_zip(ndc_resp.content, ndc_map, fetched_at)
        run_notes.append(
            f"NDC（景氣對策信號）：由 {ndc.DATASET_API_URL} 取得下載網址 {ndc_resp.download_url}；"
            f"ZIP 內「{ndc.MEMBER}」時間 {ndc_resp.member_time}；燈號代碼 藍=1、黃藍=2、綠=3、黃紅=4、紅=5（去除前後空白後轉換）；"
            "「-」佔位視為缺值；來源每月回溯修正歷史，未提供發布日，release_date 留空。"
        )
    except FetchError as err:
        ndc_frames, ndc_errors = {}, {s.series_id: FetchError("NDC", s.series_id, err.message) for s in ndc_specs}
    for spec in ndc_specs:
        if spec.series_id in ndc_errors:
            record_error(ndc_errors[spec.series_id])
            continue
        frame = ndc_frames[spec.series_id]
        frames["NDC"].append(frame)
        results.append(summarize(frame, spec, today))
        print(f"ok   NDC   {spec.series_id}: {len(frame)} rows")

    # ---- B5. World Bank Pink Sheet monthly (link parsed from the official page) -------
    wb_specs = specs_for("WB")
    wb_map = {s.key: s.series_id for s in wb_specs}
    try:
        wb_resp = worldbank.fetch_xlsx(manual_url=source_config.WORLD_BANK_MONTHLY_XLSX_URL)
        archive("wb", "CMO-Historical-Data-Monthly", "xlsx", wb_resp.content)
        wb_frames, wb_errors, wb_units = worldbank.parse_xlsx(wb_resp.content, wb_map, fetched_at)
        origin = (
            "使用設定檔 source_config.WORLD_BANK_MONTHLY_XLSX_URL 的手動網址"
            if wb_resp.url_origin == "manual"
            else f"由官方頁面 {worldbank.PAGE_URL} 解析最新連結"
        )
        run_notes.append(
            f"WB（Pink Sheet 月頻）：{origin}：{wb_resp.url}；Last-Modified {wb_resp.last_modified}；"
            "欄位依標題名稱定位（" + "、".join(f"{k} {wb_units.get(v, '')}" for k, v in wb_map.items()) + "）；release_date 留空。"
        )
    except FetchError as err:
        wb_frames, wb_errors, wb_units = {}, {s.series_id: FetchError("WB", s.series_id, err.message) for s in wb_specs}, {}
    for spec in wb_specs:
        if spec.series_id in wb_errors:
            record_error(wb_errors[spec.series_id])
            continue
        frame = wb_frames[spec.series_id]
        frames["WB"].append(frame)
        results.append(summarize(frame, spec, today, source_units=wb_units.get(spec.series_id)))
        print(f"ok   WB    {spec.series_id}: {len(frame)} rows")

    # ---- C. Yahoo Finance -----------------------------------------------------------
    yahoo_specs = specs_for("YAHOO")
    for spec in yahoo_specs:
        try:
            hist = yahoo.fetch_history(spec.series_id, spec.key)
            if hist is not None and not hist.empty:
                archive("yahoo", vintages.safe_stem(spec.key), "csv", yahoo.history_to_csv_bytes(hist), same=yahoo.same_table)
            frame = yahoo.parse_history(hist, spec.series_id, fetched_at, spec.price_field)
        except FetchError as err:
            record_error(err)
            continue
        frames["YAHOO"].append(frame)
        results.append(summarize(frame, spec, today))
        print(f"ok   YAHOO {spec.series_id}: {len(frame)} rows")
    by_field: dict[str, list[str]] = {}
    for spec in yahoo_specs:
        label = spec.series_id if spec.key == spec.series_id else f"{spec.series_id}（{spec.key}）"
        by_field.setdefault(spec.price_field, []).append(label)
    field_desc = {"Close": "Close（auto_adjust=False，已含分割調整、未含股息調整）", "Adj Close": "Adj Close（含分割與股息調整）"}
    run_notes.append(
        "YAHOO 價格類型："
        + "；".join(f"{field_desc[f]}：{'、'.join(ids)}" for f, ids in by_field.items())
        + "。交易時段內抓取時最新一筆可能是盤中值。"
    )

    # ---- Save raw data ----------------------------------------------------------------
    for source, parts in frames.items():
        if not parts:
            continue
        out = pd.concat(parts, ignore_index=True)[COLUMNS]
        path = raw_dir / f"{source.lower()}_{run_label}.csv"
        out.to_csv(path, index=False, date_format="%Y-%m-%d")
        run_notes.append(f"輸出：{path.relative_to(repo_root).as_posix()}（{len(out)} 筆）")

    # ---- First-seen register (append-only) -------------------------------------------
    fs_path = data_dir / "first_seen.csv"
    fs = first_seen.update(fs_path, [f for parts in frames.values() for f in parts], fetched_at)
    fs_rel = fs_path.relative_to(repo_root).as_posix()
    if fs.created:
        run_notes.append(f"first_seen：建立 {fs_rel}，新增 {fs.added} 列（initial_load=True {fs.added_initial}、False {fs.added_new}）")
    else:
        detail = "、".join(f"{k} {v}" for k, v in sorted(fs.new_by_series.items()))
        run_notes.append(
            f"first_seen：{fs_rel} 新增 {fs.added} 列（initial_load=True {fs.added_initial}、False {fs.added_new}）"
            + (f"；新期間：{detail}" if detail else "")
        )

    n_saved = sum("：已另存" in n for n in vintage_notes)
    run_notes.append(
        f"原始檔保存（data/raw/vintages/，非 FRED 來源）：已另存 {n_saved}、未變更 {len(vintage_notes) - n_saved}"
        + "".join(f"\n  - {n}" for n in vintage_notes)
    )

    text = render_log(run_label, fetched_at, results, errors, run_notes, series_notes)
    log_path = write_log(text, data_dir / "logs", run_label)
    print(f"log: {log_path}")
    return 0 if not errors and all(r.passed for r in results) else 1


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    return run(args.repo_root.resolve())


if __name__ == "__main__":
    raise SystemExit(main())
