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
    wifi_pwd = getpass.getpass("Enter the 8-char Product Wi-Fi Password from the sticker (hidden): ").strip()
    if not wifi_pwd:
        print("No password entered; cancelled.")
        return
    digest = hashlib.sha512(wifi_pwd.encode("utf-8")).digest()
    mqtt_pwd = base64.b64encode(digest).decode("utf-8")
    print("\nComputed local MQTT password. Add this line to your .env file:")
    print(f"DYSON_MQTT_PASSWORD={mqtt_pwd}")


def from_mydyson_cloud() -> None:
    try:
        from libdyson_rest import DysonClient  # type: ignore[import-not-found]
    except ImportError:
        print("`libdyson-rest` is not installed. Install it first:")
        print("  .venv/bin/pip install libdyson-rest")
        print("Then re-run this script.")
        return

    email = input("Enter your MyDyson account email: ").strip()
    country = input("Enter country code (press Enter for US, e.g. US/TW/GB): ").strip().upper() or "US"
    password = getpass.getpass("Enter your MyDyson password (hidden): ")

    with DysonClient(country=country) as client:
        challenge = client.begin_login(email=email)
        print("A one-time verification code (OTP) has been sent to your email.")
        otp_code = input("Enter the OTP code from your email: ").strip()
        client.complete_login(
            challenge_id=str(challenge.challenge_id),
            otp_code=otp_code,
            email=email,
            password=password,
        )
        devices = client.get_devices()
        if not devices:
            print("No Dyson devices found on this account.")
            return
        print("\nLocal MQTT credentials retrieved (copy into .env; do not share or commit):")
        for dev in devices:
            print("-" * 50)
            print(f"Name: {dev.name} ({dev.model})")
            serial = dev.serial_number
            mqtt_cfg = dev.connected_configuration.mqtt if dev.connected_configuration else None
            if not mqtt_cfg:
                print(f"DYSON_SERIAL={serial}")
                print("(This device has no local MQTT configuration)")
                continue
            decrypted_pwd = client.decrypt_local_credentials(
                mqtt_cfg.local_broker_credentials,
                serial,
            )
            print(f"DYSON_PRODUCT_TYPE={mqtt_cfg.mqtt_root_topic_level}")
            print(f"DYSON_SERIAL={serial}")
            print(f"DYSON_MQTT_PASSWORD={decrypted_pwd}")


def main() -> None:
    print("Choose how to obtain your Dyson HJ10 local MQTT password:")
    print("  1) Compute offline from the 8-char Product Wi-Fi Password sticker")
    print("  2) Fetch via one-time MyDyson Cloud OTP login (for newer models without a sticker)")
    choice = input("Enter 1 or 2: ").strip()
    if choice == "1":
        from_wifi_sticker()
    elif choice == "2":
        from_mydyson_cloud()
    else:
        print("Invalid selection.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
