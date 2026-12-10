# Macro-Cycle-Monitor

總體經濟衰退預警的決策輔助工具：以「美國衰退」與「全球製造業循環」兩個視角、四階段傳導鏈呈現風險走到哪一步、證據在哪、哪裡互相矛盾，最終判斷由人做出。

- 設計文件：[`docs/DESIGN.md`](docs/DESIGN.md)
- 開發規則與進度：[`CLAUDE.md`](CLAUDE.md)

## 開發

```bash
pip install -e ".[dev]" -c constraints.txt
pytest
```

升級套件時須同步修改 `constraints.txt`（直接相依套件的精確版本，CI 依此安裝）。

金鑰放在 repo 根目錄的 `.env`（不進版控），欄位見 `.env.example`。

## 抓取資料（第 1 階段：資料層）

```bash
python -m macro_cycle.run_fetch
```

輸出長格式資料到 `data/raw/<source>_<YYYY-MM-DD_HHMM>.csv`，資料品質日誌到 `data/logs/fetch_log_<YYYY-MM-DD_HHMM>.md`（皆不進版控）。OECD 回應快取於 `data/cache/oecd/`（24 小時內重用）。
