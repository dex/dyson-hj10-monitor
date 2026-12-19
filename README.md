# Dyson HJ10 Local Monitor

A lightweight, read-only local web app for monitoring the **Dyson HushJet Purifier Compact (HJ10 / ProductType 897)** over LAN MQTT—no cloud dependency at runtime.

在區域網路內即時觀測 Dyson HJ10 的空氣品質（PM2.5 / PM10）、運轉狀態、HEPA 與活性碳雙濾網壽命，並保存歷史趨勢。

![Dyson HJ10 Dashboard](docs/screenshot.png)

## 功能特色
- **即時狀態推送（SSE）**：低延遲顯示電源、自動／睡眠模式、風速檔位、PM2.5 / PM10 與連線狀態。
- **雙濾網壽命與警戒提醒**：獨立呈現 HEPA 與活性碳濾網壽命（低於 20% 警示），PM2.5 超過 35 µg/m³ 時卡片高亮警戒。
- **歷史趨勢圖表**：以 SQLite（WAL 模式）節流儲存數據，支援 `1 小時`、`24 小時`、`7 天` 區間查詢與自動降採樣。
- **Mock / 區網 MQTT 雙模式**：內建模擬器供離線開發與測試，切換 `DATA_SOURCE=mqtt` 即可直連區網裝置。

## 快速開始

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

啟動服務（預設為 `mock` 模擬模式）：

```bash
uvicorn app.main:app --reload
```

打開瀏覽器訪問 `http://127.0.0.1:8000`。

## 連線真實 Dyson HJ10（區網 MQTT）

1. 掃描區網找出 HJ10 的 IP 與序號：
   ```bash
   python scripts/discover_dyson.py 192.168.1.0/24
   ```
2. 在本機安全取得區網 MQTT 密碼：
   ```bash
   # 若機身沒有 Wi-Fi 密碼貼紙，需先安裝 libdyson-rest 透過 MyDyson OTP 登入取得
   pip install libdyson-rest

   python scripts/get_dyson_credentials.py
   ```
3. 將 `DATA_SOURCE=mqtt`、`DYSON_IP`、`DYSON_SERIAL`、`DYSON_MQTT_PASSWORD` 填入 `.env` 後重新啟動服務。

## 執行測試

```bash
pytest
```

## 相關文件
- 專案規格：[SPEC.md](SPEC.md)
- AI 開發規範與護欄：[AGENTS.md](AGENTS.md)
