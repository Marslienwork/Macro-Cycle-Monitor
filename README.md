# Macro-Cycle-Monitor

總體經濟衰退預警的決策輔助工具：以「美國衰退」與「全球製造業循環」兩個視角、四階段傳導鏈呈現風險走到哪一步、證據在哪、哪裡互相矛盾，最終判斷由人做出。

- 設計文件：[`docs/DESIGN.md`](docs/DESIGN.md)
- 開發規則與進度：[`CLAUDE.md`](CLAUDE.md)

## 開發

```bash
pip install -e ".[dev]"
pytest
```

金鑰放在 repo 根目錄的 `.env`（不進版控），欄位見 `.env.example`。
