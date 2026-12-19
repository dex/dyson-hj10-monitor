#!/usr/bin/env python3
"""Helper script to obtain Dyson HJ10 local MQTT password locally.

Supports two modes:
  1. Compute from the 8-char Product Wi-Fi Password sticker (offline, SHA-512 + Base64).
  2. Fetch decrypted local credentials via MyDyson Cloud OTP login (requires `libdyson-rest`).

Run directly in your own terminal so credentials never enter chat logs.
"""

from __future__ import annotations

import base64
import getpass
import hashlib
import sys


def from_wifi_sticker() -> None:
    wifi_pwd = getpass.getpass("請輸入機身/說明書上的 8 碼 Product Wi-Fi Password（輸入不會顯示）: ").strip()
    if not wifi_pwd:
        print("未輸入密碼，已取消。")
        return
    digest = hashlib.sha512(wifi_pwd.encode("utf-8")).digest()
    mqtt_pwd = base64.b64encode(digest).decode("utf-8")
    print("\n已計算出區網 MQTT 密碼，請將以下這行貼到專案的 .env 檔案中：")
    print(f"DYSON_MQTT_PASSWORD={mqtt_pwd}")


def from_mydyson_cloud() -> None:
    try:
        from libdyson_rest import DysonClient  # type: ignore[import-not-found]
    except ImportError:
        print("尚未安裝 `libdyson-rest`，請先執行：")
        print("  .venv/bin/pip install libdyson-rest")
        print("安裝完成後再重新執行本腳本。")
        return

    email = input("請輸入 MyDyson 帳號 Email: ").strip()
    country = input("請輸入國家代碼（台灣請直接按 Enter 使用 TW）: ").strip().upper() or "TW"
    password = getpass.getpass("請輸入 MyDyson 密碼（輸入不會顯示）: ")

    with DysonClient(country=country) as client:
        challenge = client.begin_login(email=email)
        print("已寄出一次性驗證碼（OTP）到你的信箱。")
        otp_code = input("請輸入信箱收到的 OTP 驗證碼: ").strip()
        client.complete_login(
            challenge_id=str(challenge.challenge_id),
            otp_code=otp_code,
            email=email,
            password=password,
        )
        devices = client.get_devices()
        if not devices:
            print("此帳號下找不到任何 Dyson 裝置。")
            return
        print("\n成功取得裝置區網憑證（請複製到 .env，切勿分享或 commit）：")
        for dev in devices:
            print("-" * 50)
            print(f"名稱: {dev.name} ({dev.model})")
            serial = dev.serial_number
            mqtt_cfg = dev.connected_configuration.mqtt if dev.connected_configuration else None
            if not mqtt_cfg:
                print(f"DYSON_SERIAL={serial}")
                print("（此裝置無區網 MQTT 設定）")
                continue
            decrypted_pwd = client.decrypt_local_credentials(
                mqtt_cfg.local_broker_credentials,
                serial,
            )
            print(f"DYSON_PRODUCT_TYPE={mqtt_cfg.mqtt_root_topic_level}")
            print(f"DYSON_SERIAL={serial}")
            print(f"DYSON_MQTT_PASSWORD={decrypted_pwd}")


def main() -> None:
    print("請選擇取得 Dyson HJ10 區網 MQTT 密碼的方式：")
    print("  1) 我有機身/說明書上的 8 碼 Wi-Fi 密碼貼紙（離線計算）")
    print("  2) 透過 MyDyson 帳號一次性 OTP 登入取得（新款無貼紙適用）")
    choice = input("請輸入 1 或 2: ").strip()
    if choice == "1":
        from_wifi_sticker()
    elif choice == "2":
        from_mydyson_cloud()
    else:
        print("無效的選項。", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
