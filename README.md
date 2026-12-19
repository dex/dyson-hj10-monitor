# Dyson HJ10 Local Monitor

A lightweight, read-only local web app for monitoring the **Dyson HushJet Purifier Compact (HJ10 / ProductType 897)** over LAN MQTT—no cloud dependency at runtime.

![Dyson HJ10 Dashboard](docs/screenshot.png)

## Features
- **Real-Time Updates (SSE)**: Streams live power state, auto/night mode, fan speed, PM2.5 / PM10 readings, and connection status.
- **Dual Filter Life & Air Quality Alerts**: Displays HEPA and carbon filter life separately (warning below 20%) and highlights PM2.5 levels above 35 µg/m³.
- **Historical Trend Charts**: Persists throttled readings to SQLite (WAL mode) with `1h`, `24h`, and `7d` views plus automatic downsampling.
- **Mock & Local MQTT Adapters**: Built-in simulator for offline development and testing; switch `DATA_SOURCE=mqtt` to connect directly to a device on your LAN.

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Start the server (defaults to `mock` mode):

```bash
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000` in your browser.

## Connecting to a Real Dyson HJ10 (Local MQTT)

1. Discover the HJ10 IP address and serial number on your LAN:
   ```bash
   python scripts/discover_dyson.py 192.168.1.0/24
   ```
2. Obtain your local MQTT password securely on your machine:
   ```bash
   # If your device has no Wi-Fi password sticker, install libdyson-rest
   # to fetch decrypted local credentials via a one-time MyDyson OTP login:
   pip install libdyson-rest

   python scripts/get_dyson_credentials.py
   ```
3. Set `DATA_SOURCE=mqtt`, `DYSON_IP`, `DYSON_SERIAL`, and `DYSON_MQTT_PASSWORD` in `.env`, then restart the server.

## Running Tests

```bash
pytest
```

## Documentation
- Project specification: [SPEC.md](SPEC.md)
- AI development guardrails: [AGENTS.md](AGENTS.md)
