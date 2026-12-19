#!/usr/bin/env python3
"""Read-only smoke test against a live Dyson HJ10 on the local LAN."""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import Settings
from app.models import DeviceSnapshot
from app.sources.mqtt import MqttDataSource


def main() -> None:
    cfg = Settings.from_env(PROJECT_ROOT / ".env")
    print(f"連線目標：{cfg.dyson_ip} (ProductType={cfg.dyson_product_type}, Serial={cfg.dyson_serial})")

    source = MqttDataSource(
        host=cfg.dyson_ip,
        serial=cfg.dyson_serial,
        password=cfg.dyson_mqtt_password,
        product_type=cfg.dyson_product_type,
    )

    received: list[DeviceSnapshot] = []
    done = threading.Event()

    def on_snapshot(snap: DeviceSnapshot) -> None:
        if snap.connection_status != "online":
            print(f"[狀態] {snap.connection_status}")
            return
        received.append(snap)
        print("\n--- 收到真實裝置回報 ---")
        print("解析結果:", json.dumps(snap.to_public_dict(), ensure_ascii=False, indent=2))
        print("原始 Payload:", snap.raw_payload)
        if len(received) >= 2:
            done.set()

    source.start(on_snapshot)
    done.wait(timeout=8.0)
    source.stop()

    if not received:
        print("\n未收到裝置回報，請確認 IP、Serial、MQTT 密碼或區網連線。")
        sys.exit(1)
    print(f"\n測試成功！共收到 {len(received)} 筆真實回報。")


if __name__ == "__main__":
    main()
