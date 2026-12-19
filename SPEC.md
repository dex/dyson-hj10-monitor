# Dyson HJ10 觀測 Web App 規格書 (`SPEC.md`)

## 1. 專案目標
打造一個在區域網路內運行的輕量級 Web App，用來即時觀測 **Dyson HushJet Purifier Compact (HJ10 / `ProductType: 897`)** 的運轉狀態、空氣品質與濾網壽命，並記錄歷史趨勢。

本專案同時作為「AI 輔助開發流程」的實戰演練，重視**清晰邊界、可測試性、低維護成本與憑證安全**。

---

## 2. 技術棧（精簡、低維護原則）
- **後端**：Python 3.11+、FastAPI、Uvicorn
- **IoT 通訊**：`paho-mqtt`（連接 HJ10 區網內建 MQTT Broker，port `1883`）
- **資料庫**：SQLite（內建 `sqlite3`，零額外服務依賴）
- **即時推送**：Server-Sent Events (SSE)，單向推送最新狀態至前端
- **前端**：單頁 HTML + Vanilla JS + Chart.js（由 FastAPI 直接提供靜態檔，不引入複雜前端建置工具）

---

## 3. 核心功能（In Scope - v1）

### 3.1 即時觀測儀表板
- **裝置連線狀態**：顯示「在線 / 離線 / 模擬模式」與最後收到資料的時間戳。
- **運轉狀態**：電源開關、風速檔位、自動模式、睡眠模式。
- **空氣品質指標**：即時顯示 HJ10 回報的空氣品質數值（如 PM2.5、PM10 等，依實際硬體回報欄位動態相容）。
- **濾網壽命**：顯示濾網剩餘壽命百分比（%）；低於 `20%` 時以醒目顏色提示更換。

### 3.2 歷史趨勢圖表
- 提供時間範圍切換：`1 小時`、`24 小時`、`7 天`。
- 以折線圖呈現 PM2.5 與風速變化趨勢。
- 後端採節流寫入（預設每 `60 秒` 寫入一筆紀錄至 SQLite），避免頻繁寫入造成資料庫膨脹。

### 3.3 資料來源抽象（Adapter 模式）
透過環境變數 `DATA_SOURCE` 切換：
- `mock`：內建 HJ10 模擬器，每 3 秒產生擬真狀態與空氣品質波動（供開發與自動化測試使用）。
- `mqtt`：直連區網內真實 Dyson HJ10（`897/<serial>/status/current`），支援斷線自動重連與定期送出狀態請求指令（`REQUEST-CURRENT-STATE` / `REQUEST-PRODUCT-ENVIRONMENT-CURRENT-SENSOR-DATA`）。

---

## 4. 明確不做（Out of Scope - v1）
為了控制一週內的實作範圍，以下功能**明確排除**：
- ❌ 遠端控制裝置（開關機、調風速、切換模式）——v1 嚴格維持唯讀觀測。
- ❌ 多台裝置管理——先專注於單台 HJ10。
- ❌ 帳號登入與權限系統——僅限個人區網內部使用。
- ❌ 內建 MyDyson 雲端常駐連線——僅透過 `.env` 讀取區網 MQTT 帳密。

---

## 5. 資料模型（SQLite）

### `telemetry_logs` 資料表
| 欄位 | 型別 | 說明 |
| --- | --- | --- |
| `id` | INTEGER PK | 自動遞增主鍵 |
| `recorded_at` | TEXT | ISO-8601 UTC 時間戳 |
| `power` | INTEGER | 電源狀態 (`1`=開, `0`=關, `NULL`=未知) |
| `auto_mode` | INTEGER | 自動模式 (`1`=開, `0`=關) |
| `night_mode` | INTEGER | 睡眠模式 (`1`=開, `0`=關) |
| `fan_speed` | TEXT | 風速檔位（如 `"0001"`~`"0010"` 或 `"AUTO"`） |
| `pm25` | INTEGER | PM2.5 數值（無效值如 `INIT`/`OFF` 存為 `NULL`） |
| `pm10` | INTEGER | PM10 數值（若裝置無回報則存 `NULL`） |
| `filter_life_pct` | INTEGER | 濾網剩餘壽命百分比 (`0`~`100`) |
| `raw_payload` | TEXT | 原始 JSON 字串（便於除錯與日後擴充欄位） |

---

## 6. 非功能需求與安全紅線
1. **機敏資訊保護**：裝置 IP、序號（Serial）、區網 MQTT 密碼**一律存放於 `.env`**，`.gitignore` 必須排除 `.env` 與 `.db` 檔案，日誌中嚴禁印出密碼。
2. **容錯能力**：即使 HJ10 斷電或區網暫時斷線，Web App 仍須正常啟動並可查閱歷史圖表；前端清楚標示「裝置離線」。
3. **可測試性**：Payload 解析器、感測器異常值（如 Dyson 常見的 `INIT`、`OFF`、`FAIL`）與資料庫讀寫皆須有單元測試覆蓋。

---

## 7. v1 驗收標準（Acceptance Criteria）
- [ ] 在 `DATA_SOURCE=mock` 下，執行單一啟動指令即可開啟儀表板，看到每秒/每數秒更新的即時數值、濾網壽命與歷史折線圖。
- [ ] 切換為 `DATA_SOURCE=mqtt` 並填入區網 HJ10 資訊後，能成功接收真實裝置的狀態與濾網壽命。
- [ ] `pytest` 全部通過，涵蓋正常 payload、異常感測值與斷線狀態處理。
- [ ] 專案內不包含任何真實裝置密碼或個人資訊。
