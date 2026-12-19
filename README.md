# Dyson HJ10 觀測 Web App

在區域網路內即時觀測 **Dyson HushJet Purifier Compact (HJ10 / ProductType 897)** 的空氣品質、運轉狀態與濾網壽命，並保存歷史趨勢。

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

執行測試：

```bash
pytest
```

## 相關文件
- 專案規格：`SPEC.md`
- AI 開發規範與護欄：`AGENTS.md`
