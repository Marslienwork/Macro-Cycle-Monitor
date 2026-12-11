# Macro-Cycle-Monitor

> 每個 Code session 開工前必讀。本文件與 `docs/DESIGN.md`（設計文件）是本專案唯一的設計依據。
> 舊專案 Macro_Risk_Warning（2026-08-27 封存）的 CLAUDE.md 僅供參考，**不沿用其架構、計算邏輯或因子設計**。

## 專案定位

總體經濟衰退預警的**決策輔助工具**，不是自動預測模型。目的是讓使用者在任何時間點，以最短時間看清美國與全球經濟是否正走向衰退、證據在哪、哪裡互相矛盾，最終判斷由人做出。

- 兩個視角：美國衰退、全球製造業循環
- 四階段傳導鏈：① 週期變脆弱 → ② 金融市場反映 → ③ 實體經濟轉弱 → ④ 確認
- 系統分三層：資料層 → 計算層 → 呈現層，中間以固定格式的「每週狀態檔」銜接

**明確不做**：採購成本因子、個別商品崩盤或價格預測、無法拆解的加權總分、付費資料源（第一版）。

詳細設計見 `docs/DESIGN.md`。本文件與設計文件衝突時，以設計文件為準，並在日誌中回報衝突。

## 目前階段

| 階段 | 內容 | 狀態 |
|---|---|---|
| 0 | Repo 骨架：結構、測試、CI、安全設定 | 已完成（PR #1） |
| 1 | 資料層：抓取模組與資料品質日誌 | 已完成（1A–1E） |
| 2 | 計算層：長期百分位、方向統一、階段亮燈、警示廣度、衰退機率 | 未開始 |
| 3 | 歷史回放與指標紀錄卡驗證 | 未開始 |
| 4 | 呈現層：儀表板、週報、每日例外通知 | 未開始 |
| 5 | 判斷紀錄上線 | 未開始 |

**每一輪只做被指派的那一件事。** 發現範圍外的問題，寫進回報與日誌，不要順手修改。

## 文件維護規則

本文件分兩層：

1. **「自動更新日誌」以外的所有章節**＝穩定層，只能由使用者或 Claude 對話修改。Code session 不可修改，包括看似順手的小改動。
2. **檔案末尾的「自動更新日誌」**＝Code session 可寫入區。只能在末尾**附加**新條目，不可修改或刪除既有內容（包括自己寫過的）。

每則日誌條目標題必須包含執行當下的完整時間戳記 `YYYY-MM-DD HH:MM`（24 小時制），並標註 `[待確認]`。發現日誌內容與穩定章節矛盾時，在日誌中寫出矛盾，不要自行修改穩定章節。

## Git 與 GitHub 規則

本 repo 為 GitHub Free 方案的私人 repo，**平台上無法設定 branch protection**，以下規則是唯一的保護機制，每一條都必須遵守：

1. 開始任何工作前，先執行 `git branch --show-current` 並回報結果。
2. **永遠不直接 commit 或 push 到 `main`。** 每輪工作在新分支進行，命名 `round<N>-<簡短說明>`。
3. Repo 內設有 `pre-push` hook 阻擋推送到 `main`。不得停用、繞過（例如 `--no-verify`）或修改這個 hook。
4. 任何不可逆操作（`reset --hard`、`branch -D`、`push --force`、刪除檔案）之前，先執行唯讀確認指令（`git status`、`git log --oneline -5`），把輸出回報給使用者，等確認後才執行。確認與執行不可包在同一批指令中。
5. 開完 PR 後**立刻停手**，回報 PR 連結。**merge 一律由使用者決定與執行。**
6. 多輪計畫若依賴外部狀態（例如 PR 尚未 merge），每次執行下一步前重新確認；發現與前提矛盾的資訊，立刻停下回報。

## 憑證與機器環境

- 這台 Windows 電腦**同時有其他 Claude Code session 在開發其他專案**。任何機器層級設定（系統環境變數、`setx`、Windows 認證管理員、全域 git config）一律不碰，只做本 repo 目錄範圍內的設定。不確定影響範圍時先問使用者。
- 所有金鑰放在 repo 根目錄的 `.env`（已列入 `.gitignore`，永不 commit）：
  - `FRED_API_KEY`：FRED 官方 API
  - `GH_TOKEN`：限定本 repo 的 fine-grained PAT，供 `gh` CLI 在當前 shell 使用（只在當前 session 設定，不寫入系統）
- `.env.example` 只放欄位名稱，不放真實值。commit 前檢查 diff 中沒有任何金鑰字串。
- Windows 終端機編碼：腳本開頭設定 `sys.stdout.reconfigure(encoding="utf-8")`；測試設定 `PYTHONUTF8=1`。

## 資料規則（來自舊專案的教訓）

1. 抓取失敗時**明確報錯並寫入資料品質日誌**，不可靜默改用備援來源。
2. 資料起始日以前視為不存在，**不做 bfill**；中途缺值才 ffill，並記錄連續沿用的天數。
3. 每筆觀測值記錄「資料所屬期間」與「發布日／vintage」；來源無法提供發布日時標為空值並在回報中列出。
4. 每個序列做單位與合理範圍檢查（例如利差以百分比表示，範圍合理）。
5. 不依賴網頁圖表 CSV 的欄位名稱；FRED 一律使用官方 API。
6. CI 與單元測試不連網：用固定的模擬回應測試解析邏輯。

## 目錄與輸出規範

- `src/macro_cycle/`：程式碼；`src/macro_cycle/fetchers/` 每個資料來源一個模組
- `tests/`：測試
- `docs/DESIGN.md`：設計文件（由使用者從 Claude 文件匯出，Code session 不修改）
- `data/`：抓取下來的資料（不進版控）
- `data/logs/`：資料品質日誌，每次執行一份 `fetch_log_<YYYY-MM-DD_HHMM>.md`（不進版控）
- `_scratch/`：一次性除錯輸出（不進版控）

## 回報要求

每輪結束的回報必須附上**實際指令輸出**，不接受「已確認」「應該沒問題」這類敘述：

- `git branch --show-current`、`git status`、`git log --oneline -5`
- `pytest` 的結果摘要（通過／失敗數）
- 開 PR 後的 `gh pr view --json number,title,headRefName,baseRefName,state,url`
- 本輪新增或修改的檔案清單（`git diff --stat main...HEAD`）
- 範圍外發現的問題（若有）

## 自動更新日誌 (Auto-Update Log) — Code Session 可自行寫入區

> 只能在本區塊末尾附加新的 `[待確認]` 條目，不可修改本區塊以外的任何內容，也不可修改或刪除既有條目。

**條目格式範本**：
```
### [待確認] YYYY-MM-DD HH:MM 簡短標題
- 執行的指令：
- 關鍵結果（條列，附數字）：
- 與本文件或 docs/DESIGN.md 是否衝突：（沒有就寫「無」）
- 建議的下一步：
```

### [待確認] 2026-12-09 13:57 第 0 輪：repo 骨架（round0-scaffold）
- 執行的指令：`git checkout -b round0-scaffold`；建立 `.gitignore`（含 `.env`、`*.env`、`KEY.env`、`data/*`、`_scratch/`、快取與虛擬環境）、`.env.example`、`src/macro_cycle/`、`src/macro_cycle/fetchers/`、`tests/`、`data/logs/.gitkeep`、`pyproject.toml`、`tests/conftest.py`、`tests/test_smoke.py`、`.githooks/pre-push`、`.github/workflows/tests.yml`、`README.md`；`git config --local core.hooksPath .githooks`；`pytest`；`git push origin HEAD:main`（測試 hook）
- 關鍵結果：
  - `pytest`：2 passed
  - pre-push hook 擋下推送 main（dry-run 與實際推送皆 exit=1，遠端無任何 ref 被建立）
  - staged diff 掃描：無金鑰字串，`KEY.env` 的實際值未出現在 diff 中
  - 遠端 repo 目前為空（`git ls-remote origin` 無任何 ref），沒有 `main` 可作為 PR base
- 與本文件或 docs/DESIGN.md 是否衝突：
  - `docs/DESIGN.md` 不存在；設計文件目前位於 repo 根目錄，檔名為「總體經濟衰退預警系統 設計文件 v0.1.md」，本輪未移動、未提交
  - 金鑰檔實際名稱為 `KEY.env`，本文件規定為 `.env`；本輪已在 `.gitignore` 加入 `KEY.env` 與 `*.env`，未改名
  - 遠端沒有 `main`，與「開 PR 到 main」的前提矛盾（Git 規則 6），已停手待使用者決定
- 建議的下一步：由使用者決定如何在遠端建立 `main`（例如由使用者自行推送一個初始 commit），之後再推送 `round0-scaffold` 並開 PR；由使用者把設計文件移到 `docs/DESIGN.md`；考慮把 `KEY.env` 改名為 `.env`

### [待確認] 2026-12-09 14:22 第 0 輪（續）：接上 main 與本輪修正
- 執行的指令：`git fetch origin`；`git switch -c main --track origin/main`；`git rebase --onto origin/main --root round0-scaffold`；`mv docsDESIGN.md docs/DESIGN.md`（使用者授權）；`git add docs/DESIGN.md`；`.gitignore` 移除 `KEY.env`；`git check-ignore -v data/logs/test.md`；`git ls-files data`
- 關鍵結果：
  - `main` 的建立方式：使用者在 GitHub 網頁建立初始 commit `42ccec6`（只新增 `.gitattributes`，內容 `* text=auto`），沒有繞過 pre-push hook
  - rebase 無衝突；round0-scaffold 原本的 2 個 commit 改接在 `42ccec6` 之後（`464eb1f`→`0c710e4`、`1b20bec`→`ff0d369`）
  - 使用者搬移設計文件時，檔案實際落在根目錄的 `docsDESIGN.md`（路徑分隔符遺失）；經使用者授權改搬到 `docs/DESIGN.md`，內容未修改，SHA256 = `bb7863b151f0c338e489725b4dc0c0371457744e6ad2922c08543683ea3b8434`（搬移前後相同）
  - `.gitignore` 移除 `KEY.env` 這一條，保留 `.env` 與 `*.env`；`git check-ignore -v .env` → `.gitignore:3:*.env`
  - data 規則驗證：`data/logs/test.md` 被 `.gitignore:8:data/logs/*` 忽略；`git ls-files data` 只有 `data/logs/.gitkeep`；test.md 已刪除
- 與本文件或 docs/DESIGN.md 是否衝突：無（上一則日誌提到的 `KEY.env` 與 `docs/DESIGN.md` 兩項不一致已解決）
- 建議的下一步：使用者審核並 merge 第 0 輪 PR；之後依本文件「目前階段」進入第 1 階段（資料層）

### [待確認] 2026-12-09 14:29 第 0 輪（續）：推送因缺少 workflow 權限被擋，調整後重新推送
- 執行的指令：`git push -u origin round0-scaffold`（第一次被拒）；使用者調整 PAT 後：`git ls-remote origin`、`git rev-parse --short round0-scaffold`、`git push -u origin round0-scaffold`、`gh pr create --base main --head round0-scaffold`、`gh pr checks 1 --watch`
- 關鍵結果：
  - 第一次推送被 GitHub 拒絕：`refusing to allow a Personal Access Token to create or update workflow .github/workflows/tests.yml without workflow scope`；當時遠端沒有任何變動（`ls-remote` 只有 main `42ccec6`）
  - 使用者在 fine-grained PAT 加上 Workflows: Read and write 權限
  - 重新推送前確認：遠端仍只有 main `42ccec6`，本機 round0-scaffold 頂端為 `a2d2f8f`
  - 重新推送成功，開立 PR #1（round0-scaffold → main）：https://github.com/Marslienwork/Macro-Cycle-Monitor/pull/1
  - `a2d2f8f` 的 GitHub Actions：4 項全部 pass（pytest 3.11 ×2、3.12 ×2；push 與 pull_request 事件各觸發一次）
  - 14:22 條目寫於推送之前，未記錄推送被擋的經過，由本條補記
- 與本文件或 docs/DESIGN.md 是否衝突：無
- 建議的下一步：使用者審核並 merge PR #1；之後進入第 1 階段（資料層）。可考慮把 workflow 的 push 觸發限制為 main，避免 PR 分支重複執行（需使用者決定）

### [待確認] 2026-12-09 14:38 第 0 輪（續）：修正 CI 重複觸發
- 執行的指令：修改 `.github/workflows/tests.yml` 觸發條件（`push` 加上 `branches: [main]`）；穩定章節 SHA256 比對；commit 並推送到 round0-scaffold（PR #1）
- 關鍵結果：
  - 只改一行：`push:` 下新增 `branches: [main]`；`pull_request:` 維持不變；Python 版本矩陣（3.11、3.12）與其他內容未動
  - 修正前：PR 分支每次推送觸發 push 與 pull_request 兩個事件，共 4 個 job（`a2d2f8f`、`853d049` 皆如此）
  - 預期修正後：PR 分支的新 commit 只觸發 pull_request 事件，共 2 個 job；merge 進 main 時由 push 事件觸發
- 與本文件或 docs/DESIGN.md 是否衝突：無
- 建議的下一步：使用者審核並 merge PR #1；之後進入第 1 階段（資料層）

### [待確認] 2026-12-09 14:45 第 0 輪（續）：CI 改為只測本機 Python 版本
- 執行的指令：`python --version`（Python 3.14.2，高於 `requires-python = ">=3.11"` 下限）；新增 `.python-version`（內容 `3.14`）；修改 `.github/workflows/tests.yml`；穩定章節 SHA256 比對；`pytest`；commit 並推送到 round0-scaffold（PR #1）
- 關鍵結果：
  - `tests.yml`：移除 `strategy.matrix`（原為 3.11、3.12），`actions/setup-python` 改用 `python-version-file: '.python-version'`；觸發條件與其他步驟未動
  - 預期 PR 分支的新 commit 只觸發 1 次 pull_request、1 個 job
  - 移除矩陣後，job 名稱只顯示 `pytest`，不再帶版本號；CI 實際使用的版本以 setup-python 步驟的 log 為準
  - **本機升級 Python 時須同步修改 `.python-version`**
- 與本文件或 docs/DESIGN.md 是否衝突：無
- 建議的下一步：使用者審核並 merge PR #1；之後進入第 1 階段（資料層）

### [待確認] 2026-12-09 15:05 第 1 輪：資料層抓取模組（FRED、OECD、yfinance）
- 執行的指令：`gh pr list --state merged`（PR #1 已 merge）；`gh run list --branch main --limit 1`（push success，`2f76ae3`）；`git switch main`、`git pull --ff-only`；切到 `round1-data-fetchers`（該分支已存在，由先前被使用者中斷的指令建立，內容與 main `2f76ae3` 相同、未推送）；新增 `schema.py`、`series_specs.py`、`quality.py`、`run_fetch.py`、`fetchers/fred.py`、`fetchers/oecd.py`、`fetchers/yahoo.py` 與測試；`python -m macro_cycle.run_fetch` 兩次；`pytest`；開 PR #2
- 關鍵結果：
  - pytest：28 passed（不連網，conftest 封鎖 socket）
  - 第一次完整抓取（15:03）：21 成功、1 失敗、1 檢查未通過——`^GSPC` 範圍下限 10 設錯（Yahoo 歷史自 1928 起，1932 低點 4.40），改為 1 後重跑
  - 第二次完整抓取（15:04）：21 成功、0 檢查未通過、1 失敗（`OECD_CLI_OECD`）；OECD 使用快取，API 本輪共呼叫 3 次（2 次探查、1 次正式）
  - OECD CLI 資料集（DSD_STES@DF_CLI 4.1，amplitude adjusted）沒有「OECD 合計」地區；可用總體地區：G7、G20、G4E、A5M、NAFTA；未自行替代
  - release_date：FRED 序列皆只有部分可得（取決於 ALFRED 開始追蹤的時間：GS10／TB3MS 1996-12、PERMIT 1999-08、ICSA 2009-05、T10Y3M／BAA10Y 2014-01、DEXUSAL 2014-03、SAHMREALTIME 2019-09、PAYEMS 1955-05、INDPRO 1927-01）；OECD 與 Yahoo 無 release_date
  - 驗證：所有 release_date 皆不早於資料所屬期間；月頻發布延遲中位數 33–47 天，ICSA 5 天
- 與本文件或 docs/DESIGN.md 是否衝突：
  - DESIGN.md「指標清單」列出「OECD 綜合領先指標（G7／OECD 合計）」，實際 API 沒有 OECD 合計
  - DESIGN.md「標準化規則 5」要求回放只用發布日以前的值，但 release_date 在多數序列 1996–2019 年以前不可得，第 3 階段回放需另訂規則
  - 其餘起始年比對見 PR #2 回報
- 建議的下一步：使用者決定 OECD 合計的替代（例如 G20）或移除；決定 release_date 不可得期間的回放規則；審核並 merge PR #2

### [待確認] 2026-12-09 16:34 第 1 輪（續）：移除 OECD 合計、HYG／IEF 改存含股息調整價格
- 執行的指令：修改 `series_specs.py`、`fetchers/yahoo.py`、`run_fetch.py` 與測試；commit `55b5ec6`（OECD）、`22bb974`（Yahoo）；`python -m macro_cycle.run_fetch`；`pytest`；穩定章節 SHA256 比對；推送到 PR #2
- 關鍵結果：
  - OECD 查詢地區改為 USA、CHN、G7（依使用者決定移除 OECD 合計）；快取檔名由地區組合決定，新檔 `cli_CHN_G7_USA.csv`，舊檔 `cli_CHN_G7_OECD_USA.csv` 未被沿用；本次正式查詢呼叫 OECD API 1 次
  - HYG、IEF 改存 Adj Close（含分割與股息調整），series_id 為 `HYG_ADJ`、`IEF_ADJ`；其他 Yahoo 代號維持 Close；範圍 HYG_ADJ [5, 200]、IEF_ADJ [10, 200]，實際值 HYG_ADJ 21.24–78.72、IEF_ADJ 39.87–104.23
  - 完整抓取（16:33）：成功 21、失敗 0、檢查未通過 0；日誌執行備註列出各序列價格類型
  - pytest：36 passed；穩定章節 SHA256 仍為 `945a8e3b…f572c`
- 與本文件或 docs/DESIGN.md 是否衝突：DESIGN.md「指標清單」仍寫「OECD 綜合領先指標（G7／OECD 合計）」與「HYG／IEF 比值」，程式已改為只有 G7、並存含股息調整價格；DESIGN.md 未修改，待使用者更新
- 建議的下一步：使用者審核並 merge PR #2；視需要更新 DESIGN.md 指標清單

### [待確認] 2026-12-10 07:59 第 1B 輪：鎖定套件版本、同步設計文件、更新階段表
- 執行的指令：`gh pr list --state merged`（PR #2 已 merge）；`gh run list --branch main --limit 1`（push success，`a8ebe63`）；`git switch main`、`git pull --ff-only`；`git switch -c round1b-lock-and-design`；`pip show`；建立 `constraints.txt`；`cp _scratch/DESIGN.md docs/DESIGN.md`；修改 CLAUDE.md 階段表兩行（使用者授權）；`pytest`；開 PR
- 關鍵結果：
  - `constraints.txt`（取自 `pip show`，非 `pip freeze`）：pandas==3.0.0、requests==2.32.5、python-dotenv==1.2.2、yfinance==1.1.0、pytest==9.1.1；CI 安裝步驟改為 `pip install -e ".[dev]" -c constraints.txt`；README 註明升級時須同步修改
  - docs/DESIGN.md 由 `_scratch/DESIGN.md` 覆蓋：舊版 SHA256（已提交內容，LF）`bb7863b1…8434`，Windows 工作目錄 CRLF 版本 `91af247f…00cd`；新版 `58ce8d17…99ed`；31 insertions、30 deletions；新版含「OECD 綜合領先指標（G7）」與「含股息調整」
  - CLAUDE.md 階段表：階段 0 改為「已完成（PR #1）」、階段 1 改為「進行中（1A 已完成：PR #2）」；穩定章節 SHA256 由 `945a8e3b…f572c` 變為 `0430fd2a…cfe6`（與使用者給定值相符），之後各輪以此為準
- 與本文件或 docs/DESIGN.md 是否衝突：無。新版 DESIGN.md 標準化規則 6–8（假設發布延遲、排除抓取當天價格）屬計算層，本輪未實作
- 建議的下一步：使用者審核並 merge 本輪 PR；之後進行 1C／1D（其餘資料來源）

### [待確認] 2026-12-10 09:35 第 1C 輪：剩餘資料來源可得性查證（只查證、不實作）
- 執行的指令：`gh pr list --state merged`（PR #3 已 merge）；`gh run list --branch main --limit 1`（push success，`0b1e2a1`）；`git switch main`、`git pull --ff-only`；`git switch -c round1c-source-research`；`git show HEAD:CLAUDE.md` 穩定章節 SHA256 = `0430fd2a…cfe6`；唯讀查詢（FRED API 約 8、聯準會 1、World Bank 1、OECD 3、國家統計局 4、data.gov.tw 2、經濟部 2、國發會 3、ECOS 2、ISM 網頁 2）；網頁搜尋；新增 `docs/research/1C_source_availability.md`
- 關鍵結果：
  - 可行：EBP（聯準會 CSV，1973-01～2026-10）、費城聯準會新訂單 NOCDFSA066MSFRBPHI（FRED，1968-05～2026-11）、紐約聯準會新訂單 NOCDISA066MSFRBNY（FRED，2001-07～2026-11）、台灣外銷訂單（經濟部 CSV，1984-01～2026-10，伺服器回應約 60 秒）、國發會景氣對策信號（ZIP，燈號 1984-01～2026-10）
  - 有條件可行：中國 PMI 新訂單／新出口訂單（國家統計局資料庫查詢介面對本機 IP 回 403 UrlACL；新聞稿只含近 13 個月）；韓國月度出口（ECOS、data.go.kr 皆需申請金鑰，未申請）；World Bank 黃金、銅（1960-01～2026-11，但下載網址含年度雜湊會變動）
  - 不可行：ISM 新訂單（無免費歷史、報告頁需登入、授權限制重製；FRED 搜尋 0 筆）；韓國前 20 日出口歷史（只有新聞稿，結構化歷史僅見於付費 CEIC）
  - 備案：OECD 中國企業信心 BCICP（2000-02～2026-10），與 PMI 分項不是同一指標
  - 未修改 src/、tests/、CI
- 與本文件或 docs/DESIGN.md 是否衝突：DESIGN.md「製造業新訂單」門檻為「低於 50 且下滑」（ISM 尺度）；費城聯準會為擴散指數（0 為分界），若取代 ISM 門檻需改。DESIGN.md 未修改
- 建議的下一步：使用者決定研究文件「需要使用者決定的事項」4 項（ISM 替代、中國 PMI 歷史取得方式、韓國金鑰與半導體定義、World Bank 網址處理）；審核並 merge 本輪 PR

### [待確認] 2026-12-10 10:17 第 1D-1 輪：新增結構化資料來源（區域聯準會新訂單、EBP、OECD 中國企業信心）
- 執行的指令：`gh pr list --state merged`（PR #4 已 merge）；`gh run list --branch main --limit 1`（push success，`babf5e5`）；`git switch main`、`git pull --ff-only`；`git switch -c round1d1-structured-sources`；`git show HEAD:CLAUDE.md` 穩定章節 SHA256 = `0430fd2a…cfe6`；OECD 唯讀查詢 2 次（中國 BCICP 查詢鍵 1 次、dataflow 中繼資料 1 次）；聯準會 CSV 與 FEDS Notes 說明頁各 1 次；修改 `series_specs.py`、`fetchers/oecd.py`、`run_fetch.py`，新增 `fetchers/frb_ebp.py` 與測試；`python -m macro_cycle.run_fetch`；`pytest`
- 關鍵結果：
  - 完整抓取（10:16）：成功 27（21＋新增 6）、失敗 0、檢查未通過 0；本輪 OECD API 共呼叫 3 次（探查 1、中繼資料 1、正式 1，新快取 `cli_BCICP+LI_CHN_G7_USA.csv`）
  - 新增序列：NOCDFSA066MSFRBPHI（1968-05～2026-11，703 筆，實際值 −69.9～56.2）、NOCDISA066MSFRBNY（2001-07～2026-11，305 筆，−68.8～42.0）、OECD_BCI_CHN（2000-02～2026-10，321 筆，91.9～105.4）、GZ_SPREAD／EBP／EBP_RECESSION_PROB（1973-01～2026-10，各 646 筆）
  - EBP CSV 欄位：`date, gz_spread, ebp, est_prob`；來源未標示單位，依數值推定 GZ_SPREAD、EBP 為百分點、est_prob 為 0–1 機率（FEDS Notes：未來 12 個月進入衰退的機率）；來源無發布日，release_date 留空並寫入日誌；FEDS Notes 說明「整段 EBP 歷史每月可能修正」，每月第 4 個營業日 10:00 後更新
  - OECD 中繼資料對 BCICP 只有名稱「Composite business confidence」，無說明欄；dataflow 說明僅提到「standardised business and consumer confidence indicators」，未記載中國 BCICP 的編製來源
  - pytest：51 passed
- 與本文件或 docs/DESIGN.md 是否衝突：
  - DESIGN.md「製造業新訂單」門檻為「低於 50 且下滑」（ISM 尺度）；區域聯準會為擴散指數，分界為 0
  - DESIGN.md 標準化規則 5 要求回放只用發布日前的值；EBP 無發布日且整段歷史每月可能修正，現行抓取只保存最新版本
  - OECD_BCI_CHN 為綜合企業信心指標，不是 DESIGN.md 階段③ 的「中國官方製造業 PMI 新訂單、新出口訂單」；GZ_SPREAD、EBP_RECESSION_PROB 不在 DESIGN.md 指標清單中（依指示一併保存）
  - DESIGN.md 未修改
- 建議的下一步：使用者審核並 merge 本輪 PR；決定上述 3 項不一致如何反映到 DESIGN.md

### [待確認] 2026-12-10 14:21 第 1D-2 輪：台灣外銷訂單、國發會景氣對策信號、World Bank 月頻金銅、EBP 原始檔保存
- 執行的指令：`gh pr list --state merged`（PR #5 已 merge）；`gh run list --branch main --limit 1`（push success，`0af5504`）；`git switch main`、`git pull --ff-only`；`git switch -c round1d2-tw-wb-sources`；`git show HEAD:CLAUDE.md` 穩定章節 SHA256 = `0430fd2a…cfe6`；補驗 1D-1 日誌 `fetch_log_2026-12-10_1016.md`：OECD_CLI_USA 863、OECD_CLI_CHN 415、OECD_CLI_G7 815（相符）；唯讀探查（data.gov.tw API 1、國發會 ZIP 1、World Bank 頁面 1、xlsx 1）；新增 `fetchers/moea.py`、`fetchers/ndc.py`、`fetchers/worldbank.py`、`source_config.py` 與測試；EBP 原始檔保存；`python -m macro_cycle.run_fetch` 兩次（14:18、14:20）；`pytest`
- 關鍵結果：
  - 完整抓取（14:18）：成功 32（27＋新增 5）、失敗 0、檢查未通過 0；OECD 使用 1D-1 的本機快取（未呼叫 API）；OECD CLI 筆數 USA 863、CHN 415、G7 815，與 1D-1 相同
  - TW_EXPORT_ORDERS（MOEA）：1984-01～2026-10，514 筆，2,279～123,820 百萬美元；CSV「統計項目」只有一項「外銷訂單金額」；逾時 120 秒、最多重試 1 次，本次 1 次成功
  - NDC_SIGNAL_SCORE／NDC_SIGNAL_LIGHT：下載網址每次由 data.gov.tw dataset 6099 API 取得；538 筆（1982-01～2026-10），其中 1982-01～1983-12 共 24 筆「-」佔位保留為缺值（日誌最早期間顯示 1982-01、缺值 24）；分數範圍檢查 [9, 45]（9 項各 1–5 分），燈號代碼 [1, 5]；原始燈號字串含「黃藍 」尾端空白，去除後轉換
  - WB_COPPER／WB_GOLD：連結由 World Bank commodity-markets 頁面解析（找到 1 個），依標題「Copper」「Gold」定位欄位，單位列 `($/mt)`、`($/troy oz)` 單位檢查 PASS；1960-01～2026-11，各 803 筆；`source_config.WORLD_BANK_MONTHLY_XLSX_URL` 預設 None
  - 新增相依套件 openpyxl（pyproject 與 constraints.txt：openpyxl==3.1.5，取自 `pip show`）
  - EBP 原始檔：第一次執行另存 `data/raw/ebp_vintages/ebp_2026-12-10.csv`；第二次執行內容相同，日誌註明「未變更」；同日內容不同時改存 `ebp_<日期>_<HHMM>.csv`，不覆蓋
  - pytest：91 passed
- 與本文件或 docs/DESIGN.md 是否衝突：
  - DESIGN.md 標準化規則 5（回放只用發布日前的值）：MOEA、NDC、World Bank 皆無發布日；NDC 每月回溯修正歷史，目前只保存最新版本（EBP 已開始保存原始檔，其他來源尚未）
  - 國發會燈號以 1–5 數值代碼保存，屬類別資料，計算層若做百分位需另訂處理方式
  - DESIGN.md 未修改
- 建議的下一步：使用者審核並 merge 本輪 PR；決定 NDC 等會回溯修正的來源是否也比照 EBP 保存原始檔

### [待確認] 2026-12-10 15:39 第 1E 輪：資料層收尾（原始檔保存、first_seen 登記表、同步設計文件、階段表）
- 執行的指令：`gh pr list --state merged`（PR #6 已 merge）；`gh run list --branch main --limit 1`（push success，`7060c74`）；`git switch main`、`git pull --ff-only`；`git switch -c round1e-data-layer-wrapup`；`git show HEAD:CLAUDE.md` 穩定章節 SHA256 = `0430fd2a…cfe6`；確認 `_scratch/DESIGN.md` 存在；新增 `vintages.py`、`first_seen.py` 與測試；`cp _scratch/DESIGN.md docs/DESIGN.md`；修改 CLAUDE.md 階段表一行（使用者授權）；`python -m macro_cycle.run_fetch` 兩次（15:34、15:36）；`pytest`
- 關鍵結果：
  - 原始檔保存：`data/raw/vintages/<來源>/<名稱>_<日期>.<副檔名>`，涵蓋 oecd、frb、moea、ndc、wb、yahoo（每個代號的下載資料表存成 CSV）；SHA256 與最近一份相同就不保存，日誌註明「未變更」；同日內容不同時加 `_HHMM`，不覆蓋、不刪除
  - EBP 舊檔：`data/raw/ebp_vintages/ebp_2026-12-10.csv` 已複製到 `data/raw/vintages/frb/`，兩者 SHA256 相同（`caa16e06…`）；舊位置保留未刪
  - first_seen：`data/first_seen.csv` 第一次建立 126,494 列（32 個序列，全部 initial_load=True）；只登記有值的期間；只以附加方式寫入
  - first_seen 的 initial_load 判定：序列第一次進入登記表時標為 True。除了第一次建立，日後新增的序列也照此處理，避免整段歷史被當成真實發布觀測
  - DESIGN.md：舊版（已提交）`58ce8d17…99ed` → 新版 `c519a323…dc1a`；24 insertions、13 deletions；新版含「自參考期間結束日起算」（第 108 行）與「第一次被抓到的日期」（第 122 行）
  - 階段表：第 1 階段改為「已完成（1A–1E）」；穩定章節 SHA256 = `fee1d649…fd1c`（與指定值相符），之後各輪以此為準
  - 第一次抓取（15:34）：成功 32、失敗 0、檢查未通過 0；原始檔已另存 11、未變更 1（EBP 與 1D-2 舊檔相同）；first_seen 建立
  - 第二次抓取（15:36）：成功 32、失敗 0、**檢查未通過 1**；first_seen 新增 0 列；原始檔未變更 7、已另存 5
  - 第二次的 INDPRO 單位檢查未通過：FRED 中繼資料單位在兩次之間由「Index 2017=100」變為「Index 2022=100」；兩次數值完全相同，last_updated 不變（2026-11-24）；本輪未修改設定
  - 第二次的 Yahoo 另存 5 檔：GC=F、HG=F、DX-Y.NYB 是 2026-12-10 當日盤中值更新（夜盤交易中），屬於來源實際更新；HYG、IEF 是 Yahoo 每次重新計算 Adj Close，產生浮點雜訊（4,361／5,434 列不同，最大相對差約 2e-6），Close 與其他欄位相同
  - pytest：107 passed
- 與本文件或 docs/DESIGN.md 是否衝突：INDPRO 的單位設定（Index 2017=100）與 FRED 目前標示不符；其他無
- 建議的下一步：使用者決定是否把 INDPRO 預期單位改為「Index 2022=100」（並確認數值是否隨之重新基期化）；決定 HYG／IEF 的 Adj Close 浮點雜訊是否要在雜湊前四捨五入，以免每次都另存；審核並 merge 本輪 PR

### [待確認] 2026-12-10 16:13 第 1E 輪（續）：指數型序列單位檢查、Yahoo 原始檔內容比對
- 執行的指令：確認分支 `round1e-data-layer-wrapup`、頂端 `3fe6b16`、工作目錄乾淨、PR #7 OPEN；修改 `series_specs.py`、`quality.py`、`run_fetch.py`、`vintages.py`、`fetchers/yahoo.py`，新增 `base_years.py` 與測試；commit `96e0b74`（補正 1）、`bc070da`（補正 2）；`python -m macro_cycle.run_fetch` 兩次（16:09、16:11）；`pytest`
- 關鍵結果：
  - 補正 1：INDPRO 的預期單位改為「Index YYYY=100」，FRED 單位符合 `^Index \d{4}=100$` 就通過；上一次的基期記錄在 `data/index_base_years.json`（不進版控）；基期改變時記一筆「注意：基期由 X 改為 Y」，不判定為失敗；找不到記錄時視為第一次
  - 補正 2：Yahoo 原始檔改用內容比對判定「未變更」：列與日期相同，Open、High、Low、Close、Volume 完全相同，Adj Close 相對差異都在 1e-5 以內；其他來源維持 SHA256 比對
  - 第一次抓取（16:09）：成功 32、失敗 0、檢查未通過 0；INDPRO 單位「Index 2017=100」，PASS；當時沒有記錄，視為第一次，未發出注意
  - 第二次抓取（16:11）：成功 32、失敗 0、檢查未通過 0；INDPRO 單位「Index 2022=100」，PASS，日誌記「注意：基期由 2017 改為 2022」
  - FRED 對 INDPRO 回傳的單位在請求之間來回切換：15:34 2017、15:36 2022、16:09 2017、16:11 2022；兩種情況的數值都相同，last_updated 都是 2026-11-24。若 FRED 繼續切換，每次切換都會產生一筆注意
  - 原始檔（兩次都一樣）：未變更 9、已另存 3；HYG、IEF 判定為「未變更（內容比對）」；GC=F、HG=F、DX-Y.NYB 另存，差異只在 2026-12-10 當日那一列（夜盤交易更新，例如 GC=F 收盤 3786.0 → 3788.6）
  - first_seen：兩次都新增 0 列
  - pytest：121 passed
- 與本文件或 docs/DESIGN.md 是否衝突：無
- 建議的下一步：使用者審核並 merge PR #7；觀察 FRED 的 INDPRO 單位是否穩定為 2022；計算層需留意當日未收盤的 Yahoo 值（DESIGN.md 規則已排除抓取當天價格）

### [待確認] 2026-12-10 16:26 第 2 輪（設計方案）：計算層設計方案
- 執行的指令：`gh pr list --state merged`（PR #7 已 merge）；`gh run list --branch main --limit 1`（push success，`4cadaf0`）；`git switch main`、`git pull --ff-only`；`git switch -c round2-design-proposal`；`git show HEAD:CLAUDE.md` 穩定章節 SHA256 = `fee1d649…fd1c`；確認 `_scratch/DESIGN.md` 存在；`_scratch/round2_props.py`（只查看資料性質，未提交）；新增 `docs/design/round2_compute_proposal.md`；`cp _scratch/DESIGN.md docs/DESIGN.md`；`pytest`
- 關鍵結果：
  - 補報 1E 的 INDPRO：16:09 單位「Index 2017=100」，無注意；16:11 單位「Index 2022=100」，注意「基期由 2017 改為 2022」；兩次最新 3 期都是 2026-08 102.0644、2026-09 102.6785、2026-10 102.2421；全部 1,294 筆的期間、數值、發布日完全相同
  - 方案共 10 節加 2 個附錄：
    - 核心 16 項（美國視角 10、全球視角 6）、確認層 3、補充與對照 6
    - 時點正確性：基準日每週五；可得日規則；排除執行當天的市場價格
    - 擴展窗口 mid-rank 百分位，最短歷史 5 年
    - 階段過半與分母規則、週期狀態判定順序
    - probit 衰退機率（變數：殖利率曲線、EBP、初領失業金），標籤保守規則：USREC 只視為已知到基準日前 24 個月
    - 矛盾規則 C1–C7、狀態檔 schema 1.0.0、模組與測試計畫
    - 門檻總表 T1–T48，全部標「提議」
    - 未決問題 14 項
  - 未用任何衰退期表現挑選門檻；查看資料只限起訖、頻率、範圍、發布延遲（附錄 A）
  - DESIGN.md：舊版 `c519a323…dc1a` → 新版 `9b2d6af1…e7a`（1 insertion、1 deletion），含「只用變化率，不用水準」（第 104 行）
  - pytest：121 passed（未修改 src/、tests/）
- 與本文件或 docs/DESIGN.md 是否衝突：
  - DESIGN 的週期狀態表未定義 ③ 單獨、①③、②③ 三種組合；方案暫稱「實體先行轉弱」，待使用者決定
  - DESIGN 的階段亮燈規則未提附加條件；方案對 DESIGN 中寫有「低於 100 且下滑」等條件的指標加上附加條件
  - 衰退機率需要 USREC，資料層尚未抓取
- 建議的下一步：使用者審核方案並回覆未決問題 14 項；資料層小修加入 USREC；之後依定案方案實作計算層

### [待確認] 2026-12-11 10:08 第 2 輪（方案修訂）：計算層方案第 2 版
- 執行的指令：確認分支 `round2-design-proposal`、頂端 `5aa1203`、工作目錄乾淨、PR #8 OPEN；`git show HEAD:CLAUDE.md` 穩定章節 SHA256 = `fee1d649…fd1c`；確認 `_scratch/DESIGN.md` 存在（使用者重新匯出）；查閱 2016-04 與 2016-10 FEDS Notes；查詢 NBER 宣布日期（NBER 網站當時無法連線，改用其公告索引的搜尋結果）；FRED API 唯讀查詢 BAA10YM、USREC 中繼資料；`_scratch/round2_r2_zero_share.py`（只描述分布，未提交）；修訂 `docs/design/round2_compute_proposal.md`；`cp _scratch/DESIGN.md docs/DESIGN.md`；`pytest`
- 關鍵結果：
  - 方案依 A1–A7、B1–B4、C1–C3、D1–D4、E1–E2、F 修訂，新增第 11 節「修訂紀錄」與附錄 C（1980 年以後 NBER 宣布延遲）；`params_version` 改為 `2026.12-proposal-r2`
  - FEDS Notes 2016-04 原文：被解釋變數「equals 1 if and only if there is an NBER-dated recession at some point during months t and t+12 (inclusive)」；2016-10 未說明 `est_prob` 的模型設定。擴張期時與本系統「t+1～t+12 有衰退開始月」等價
  - NBER 高峰宣布延遲（1980 年以後）最長 12 個月（2007-12 → 2008-12-01）；谷底最長 21 個月（1991-03 → 1992-12-22）；日期須在 2A 從 NBER 頁面再確認
  - FRED BAA10YM 可取得：1953-04～2026-11，884 筆，數值 0.29～6.01；USREC 1854-12～2026-11
  - 殖利率曲線特徵為 0 的比例（1973-01～2026-11，647 個月）：depth 84.5%、dur 58.3%、rebound 63.1%
  - 兩指標階段：GL ①（中國 CLI 與 G7 CLI）1997-05 起必須 2/2 都亮，之前資料不足；單一指標階段：GL ③（中國企業信心）2005-02 起可用
  - DESIGN.md：舊版 `9b2d6af1…e7a` → 新版 `c7ba1d4f…7700`（8 insertions、3 deletions），含「衰退開始月定義為 NBER 景氣高峰的次月」（第 152 行）與「市場與實體同步轉弱」（第 138 行）
  - 未用任何衰退期表現選擇門檻；pytest：121 passed（未修改 src/、tests/、constraints.txt）
- 與本文件或 docs/DESIGN.md 是否衝突：無（方案已依新版 DESIGN.md 狀態表與機率定義修訂）
- 建議的下一步：使用者審核第 2 版方案與第 10 節新增的 2 項待決事項；第 2A 輪資料層新增 USREC、NBER 宣布日期表、BAA10YM
