# 第 1C 輪：剩餘資料來源可得性查證

查證日期：2026-12-10（Asia/Taipei）。只做唯讀查詢，未註冊、未申請任何金鑰，未修改程式。
「實測」＝本輪實際發出請求並檢查回應；「未實測」＝只依網頁搜尋結果，需日後確認。

本輪實際請求次數（約）：FRED API 8、聯準會 1、World Bank 1、OECD SDMX 3（含 1 次 403，原因為查詢鍵維度數寫錯）、國家統計局 4、data.gov.tw 2、經濟部 2（1 次逾時）、國發會 3、韓國央行 ECOS 2、ISM 網頁 2。

---

## 1. EBP（超額債券溢酬，Gilchrist–Zakrajšek）

| 項目 | 內容 |
|---|---|
| 端點 | `https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv`（實測 HTTP 200） |
| 金鑰／註冊 | 不需要 |
| 格式 | CSV，欄位 `date, gz_spread, ebp, est_prob`（est_prob 為聯準會估計的 12 個月衰退機率） |
| 頻率 | 月 |
| 期間 | 1973-01 ～ 2026-10（646 筆，實測） |
| 最新發布 | 檔案 `Last-Modified: 2026-11-05`，資料至 2026-10 → 約月底後 5 天 |
| 授權 | 聯準會網站公開資料；本輪未查到專屬授權條款全文，使用時註明出處 |
| 穩定性 | 固定網址的下載檔，非 API；沒有版本或發布日欄位，更新時間不固定（依聯準會更新節奏） |
| 結論 | **可行**。欄位單純、起始 1973 符合設計文件月頻層起點。release_date 需另行記錄（檔案 Last-Modified 只代表最新一次更新） |

## 2. 美國製造業新訂單

### 2(a) ISM 製造業新訂單指數

| 項目 | 內容 |
|---|---|
| 端點 | ISM 網站每月報告頁與 PDF（`ismworld.org`）；本輪實測報告頁轉址至 ISM 會員登入頁 |
| 金鑰／註冊 | 報告頁需登入；歷史資料須來信購買（pmireports@ismworld.org） |
| 格式 | 每月報告（HTML／PDF），無免費的歷史序列下載 |
| 頻率 | 月；次月第一個營業日發布 |
| 期間 | 無法以免費管道取得完整歷史 |
| FRED | `series/search` 查「ISM manufacturing new orders index」「NAPM new orders」皆 0 筆（實測）；ISM 序列已不在 FRED |
| 授權 | ISM 條款限制建立、重製、散布或納入其他作品任何指數或報告內容（搜尋結果節錄，全文頁需登入未能確認） |
| 穩定性 | 只能逐月解析 PDF／網頁，且有授權限制 |
| 結論 | **不可行**（第一版不使用付費資料源）。逐月抓取最新報告在技術上可行，但無免費歷史、且授權限制重製 |

### 2(b) 區域聯準會製造業調查（FRED，實測）

| series_id | 內容 | 季調 | 起始 | 最新 | 最近 3 個 vintage |
|---|---|---|---|---|---|
| **NOCDFSA066MSFRBPHI** | 費城聯準會 Current New Orders 擴散指數 | SA | 1968-05 | 2026-11 | 2026-11-19、10-15、09-17（共 148 個） |
| NOCDFNA066MNFRBPHI | 同上 | NSA | 1968-05 | 2026-11 | — |
| NOFDFSA066MSFRBPHI | 費城聯準會 Future New Orders | SA | 1968-05 | 2026-11 | — |
| NOBNDIF066MSFRBPHI | 費城聯準會 Current New Orders（2011 起；推測為非製造業調查，未確認） | SA | 2011-03 | 2026-11 | — |
| **NOCDISA066MSFRBNY** | 紐約聯準會 Empire State Current New Orders 擴散指數 | SA | 2001-07 | 2026-11 | 2026-11-16、10-15、09-15（共 153 個） |
| NOCDINA066MNFRBNY | 同上 | NSA | 2001-07 | 2026-11 | — |
| NOFDISA066MSFRBNY | 紐約聯準會 Future New Orders | SA | 2001-07 | 2026-11 | — |

（另有「Percent Reporting Increases／Decreases／No Change」等分項，見 FRED。）

| 項目 | 內容 |
|---|---|
| 端點 | FRED 官方 API（已在第 1A 輪使用） |
| 金鑰 | 既有 `FRED_API_KEY` |
| 格式 | JSON；單位 Index（增加比例 − 減少比例，0 為分界，**不是** ISM 的 50 分界） |
| 發布延遲 | 費城：參考月當月第三個週四（約月初後 18 天）；紐約：約當月 15–16 日。兩者都在參考月結束前發布 |
| 授權 | 依 FRED API 使用條款；序列說明未標註額外著作權限制 |
| 穩定性 | 官方 API，與既有 FRED 模組相同 |
| 結論 | **可行**。建議以 NOCDFSA066MSFRBPHI 取代 ISM（起始 1968，涵蓋設計文件月頻層全部 7 次衰退）。注意設計文件「低於 50 且下滑」的門檻需改為「低於 0 且下滑」，由使用者決定 |

## 3. 中國官方製造業 PMI（新訂單、新出口訂單）

| 項目 | 內容 |
|---|---|
| 端點（資料庫） | 國家統計局資料庫 `data.stats.gov.cn`：首頁 HTTP 200（已改為 JavaScript 前端）；查詢介面 `easyquery.htm` 實測 **HTTP 403，`reason:UrlACL`**（網站防火牆依來源 IP 阻擋本機） |
| 端點（新聞稿） | 英文新聞稿 `stats.gov.cn/english/PressRelease/...` 實測 HTTP 200；2026-11 的新聞稿含「New Order Index」與「New Export Order Index」，但表格只列**最近 13 個月** |
| 金鑰／註冊 | 不需要；但資料庫查詢從本機被阻擋 |
| 格式 | 資料庫為非公開文件的內部查詢介面；新聞稿為 HTML 表格 |
| 頻率 | 月；2026-11 資料於 **2026-12-01 09:30** 發布（約月底後 1 天） |
| 期間 | PMI 自 2005 年起（設計文件記載，本輪未能實測完整歷史） |
| 授權 | 官方公開統計；本輪未查到條款全文 |
| 穩定性 | 資料庫：非公開介面且已被阻擋；新聞稿：須逐月解析 HTML，歷年頁面格式可能不同 |
| 結論 | **有條件可行**。完整歷史只能（a）從其他網路位置存取資料庫，或（b）逐月解析歷年新聞稿重建（須確認新聞稿存檔涵蓋到 2005 年）；兩者都需使用者決定 |

**OECD 備案（實測）**：OECD CLI 資料集（DSD_STES@DF_CLI 4.1）中國有 `BCICP`（Composite business confidence，amplitude adjusted，單位 IX），**2000-02 ～ 2026-10，321 筆**。與第 1A 輪 OECD 模組同一資料集，可一次查詢、共用快取。注意：這是綜合企業信心指標，**不是** PMI 新訂單或新出口訂單分項，不能直接替代，只能當備案，由使用者決定。

## 4. 韓國出口

### 4(a) 月度出口與「扣除半導體」

| 來源 | 端點 | 金鑰 | 實測結果 |
|---|---|---|---|
| 韓國央行 ECOS Open API | `https://ecos.bok.or.kr/api/` | **需要**（免費申請） | 無金鑰時回傳 `INFO-100 인증키가 유효하지 않습니다`；`sample` 金鑰只能列出前幾筆表格清單（共 844 張表）。通關基準品項別出口的表格代碼**本輪無法確認** |
| 關稅廳 品目別·國家別 輸出入實績（公共資料入口網） | `data.go.kr/data/15100475/openapi.do` | **需要** serviceKey（免費申請） | 未實測（無金鑰）。依說明：HS 2／4／6／10 位碼、月別、單次查詢期間 ≤ 1 年、每月約 15 日修正前月 |

- 「扣除半導體」沒有現成序列，須自行以總出口減去 HS 8541＋8542（或依產業部定義的半導體品項）計算；定義需使用者決定。
- 歷史起始年：未實測，需取得金鑰後確認。
- 授權：公共資料，免費；條款全文未查證。
- 穩定性：官方 API，但需金鑰；單次查詢期間限制 1 年，回補歷史需多次請求。
- 結論：**有條件可行**——須使用者申請 ECOS 或 data.go.kr 金鑰後再確認表格代碼與起始年。

### 4(b) 前 20 日初值的歷史

| 項目 | 內容 |
|---|---|
| 來源 | 關稅廳每月 21 日左右發布的「1～20 日輸出入現況（暫定值）」新聞稿（例：2026-10-21 發布 10/1～20） |
| 結構化歷史 | **未找到免費的結構化歷史資料**。搜尋結果只有新聞稿（韓國政府入口、KDI 經濟資訊中心轉載）與新聞報導；CEIC 有自 2016 年起的序列，但為付費資料庫 |
| 結論 | **不可行**（免費、結構化）。替代方案：逐月解析歷年新聞稿（格式可能為 HWP／PDF，穩定性差）、或改用 4(a) 的完整月度資料，由使用者決定 |

## 5. 台灣

### 5(a) 經濟部外銷訂單（實測）

| 項目 | 內容 |
|---|---|
| 端點 | `https://service.moea.gov.tw/EE520/opendata/b.csv`（政府資料開放平臺 dataset 6845） |
| 金鑰／註冊 | 不需要 |
| 格式 | CSV（UTF-8 BOM），欄位：統計項目、資料期（民國年月，如 11510）、統計值（百萬美元）、統計值（新臺幣億元） |
| 頻率 | 月 |
| 期間 | 1984-01（民國 73 年 1 月）～ 2026-10，514 筆 |
| 最新發布 | `Last-Modified: 2026-11-20`，資料至 2026-10 → 約月底後 20 天 |
| 授權 | 政府資料開放授權條款第 1 版 |
| 穩定性 | 固定網址下載檔；**伺服器很慢**（第一次 60 秒逾時，第二次 61 秒完成），抓取需設較長逾時；平臺說明「106 年 4 月起停止發布實質指數」，此檔為名目金額 |
| 結論 | **可行**。年增率須自行計算（屬計算層） |

### 5(b) 國發會景氣指標與燈號（實測）

| 項目 | 內容 |
|---|---|
| 端點 | 政府資料開放平臺 dataset 6099，下載網址 `https://ws.ndc.gov.tw/Download.ashx?u=...`（ZIP，含 5 個 CSV 與 schema） |
| 金鑰／註冊 | 不需要 |
| 格式 | ZIP 內 `景氣指標與燈號.csv`：Date（YYYYMM）、領先／同時／落後指標綜合指數與不含趨勢指數、**景氣對策信號綜合分數**、**景氣對策信號**（紅、黃紅、綠、黃藍、藍）；另有各構成項目檔（含「外銷訂單動向指數」） |
| 頻率 | 月 |
| 期間 | 指數 1982-01 ～ 2026-10；對策信號分數與燈號 **1984-01 起**（1982–83 共 24 筆為「-」佔位） |
| 最新發布 | ZIP 內 CSV 時間 2026-11-26，資料至 2026-10 → 約月底後 26 天；最新分數 40、紅燈 |
| 授權 | 政府資料開放授權條款第 1 版 |
| 穩定性 | 下載網址含編碼參數，可能隨檔案更新而改變（需由平臺 API `data.gov.tw/api/v2/rest/dataset/6099` 取得最新網址）；每月回溯修正歷史；燈號字串含尾端空白（如「黃藍 」） |
| 結論 | **可行** |

## 6. 金銅比月頻（World Bank Pink Sheet，實測）

| 項目 | 內容 |
|---|---|
| 端點 | `https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx` |
| 金鑰／註冊 | 不需要 |
| 格式 | Excel，工作表 `Monthly Prices`；Copper（$/mt，第 64 欄）、Gold（$/troy oz，第 69 欄）；期間欄格式 `1960M01` |
| 頻率 | 月 |
| 期間 | 1960-01 ～ 2026-11（803 列）；1960-01 黃金 35、銅 715；2026-11 黃金 3821、銅 13109 |
| 最新發布 | `Last-Modified: 2026-12-02`，資料至 2026-11 → 約月底後 2 天 |
| 授權 | 世界銀行資料一般採 CC BY 4.0（本輪未在該檔頁面再次確認） |
| 穩定性 | **下載網址含雜湊與年度代碼（`-0050012026`），會隨年度或月份改變**；需從 Pink Sheet 頁面解析最新連結，或由使用者每年更新網址；欄位位置以標題名稱定位，不可寫死欄號 |
| 結論 | **有條件可行**：資料完整，但網址不固定，抓取模組需先找最新連結 |

---

## 總表

| # | 來源 | 端點類型 | 金鑰 | 頻率 | 實測期間 | 發布延遲（約） | 授權 | 結論 |
|---|---|---|---|---|---|---|---|---|
| 1 | EBP（聯準會） | 固定網址 CSV | 否 | 月 | 1973-01～2026-10 | 月底後 5 天 | 公開，條款未查到 | **可行** |
| 2a | ISM 新訂單 | 網頁／PDF（需登入） | 歷史需付費 | 月 | 無免費歷史 | 次月首個營業日 | 限制重製 | **不可行** |
| 2b | 費城聯準會新訂單 NOCDFSA066MSFRBPHI | FRED API | 既有 | 月 | 1968-05～2026-11 | 參考月第三個週四 | FRED 條款 | **可行**（建議取代 ISM） |
| 2b | 紐約聯準會新訂單 NOCDISA066MSFRBNY | FRED API | 既有 | 月 | 2001-07～2026-11 | 參考月 15–16 日 | FRED 條款 | **可行** |
| 3 | 中國 PMI 新訂單／新出口訂單 | 資料庫被阻擋；新聞稿 HTML | 否 | 月 | 新聞稿只有近 13 個月 | 月底後約 1 天 | 未查證 | **有條件可行** |
| 3 備案 | OECD 中國企業信心 BCICP | OECD SDMX API | 否 | 月 | 2000-02～2026-10 | 約 40 天以上 | OECD 條款 | 可行，但非同一指標 |
| 4a | 韓國月度出口（含品項） | ECOS／data.go.kr API | **需要** | 月 | 未實測 | 每月 1 日初值、15 日修正 | 公共資料 | **有條件可行**（待金鑰） |
| 4b | 韓國前 20 日出口歷史 | 只有新聞稿 | — | 月 | 無結構化免費歷史 | 每月 21 日 | — | **不可行** |
| 5a | 台灣外銷訂單 | 固定網址 CSV | 否 | 月 | 1984-01～2026-10 | 月底後約 20 天 | 政府開放授權 v1 | **可行**（伺服器慢） |
| 5b | 國發會景氣對策信號 | 開放平臺 ZIP | 否 | 月 | 1984-01～2026-10（燈號） | 月底後約 26 天 | 政府開放授權 v1 | **可行** |
| 6 | World Bank 黃金、銅 | Excel 下載檔 | 否 | 月 | 1960-01～2026-11 | 月底後約 2 天 | CC BY 4.0（未再確認） | **有條件可行**（網址不固定） |

## 需要使用者決定的事項

1. **美國製造業新訂單**：是否以費城聯準會 NOCDFSA066MSFRBPHI 取代 ISM；若是，設計文件門檻「低於 50」需改為擴散指數的「低於 0」。
2. **中國 PMI**：完整歷史的取得方式（換網路位置存取國家統計局資料庫、或解析歷年新聞稿），或改用 OECD BCICP（不同指標）。
3. **韓國**：是否申請 ECOS 或 data.go.kr 金鑰；「扣除半導體」的品項定義（HS 8541＋8542 或其他）；前 20 日初值無免費結構化歷史，是否改用完整月度資料。
4. **World Bank**：抓取模組自動解析最新下載連結，或由使用者定期更新網址。

## 參考來源

- 聯準會 EBP 資料檔：https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv
- FRED API `series/search`、`series`、`series/vintagedates`：https://api.stlouisfed.org/fred/
- ISM 新訂單相關頁面（搜尋結果）：https://www.ismworld.org/supply-management-news-and-reports/reports/ism-pmi-reports/pmi/december 、https://ycharts.com/indicators/us_ism_manufacturing_new_orders_index 、https://tradingeconomics.com/united-states/ism-manufacturing-new-orders
- 國家統計局 2026-11 PMI 新聞稿：https://www.stats.gov.cn/english/PressRelease/202612/t20261201_1965979.html
- 國家統計局資料庫：https://data.stats.gov.cn/
- OECD Data Explorer SDMX（DSD_STES@DF_CLI 4.1）：https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CLI,4.1/
- 韓國央行 ECOS Open API：https://ecos.bok.or.kr/api/ ；資料入口說明：https://www.data.go.kr/en/data/15059640/openapi.do
- 關稅廳品目別·國家別輸出入實績 API：https://www.data.go.kr/en/data/15100475/openapi.do
- 關稅廳前 20 日出口新聞稿轉載（KDI）：https://eiec.kdi.re.kr/policy/materialView.do?num=288360&topic=L ；CEIC 前 20 日序列（付費）：https://www.ceicdata.com/en/korea/trade-statistics-first-20-days
- 政府資料開放平臺 外銷訂單：https://data.gov.tw/dataset/6845 ；經濟部統計處調查說明：https://www.moea.gov.tw/Mns/dos/content/Content.aspx?menu_id=6805
- 政府資料開放平臺 景氣指標及燈號：https://data.gov.tw/dataset/6099
- World Bank Pink Sheet：https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/world-bank-commodities-price-data-the-pink-sheet
