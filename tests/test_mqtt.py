from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.models import DeviceSnapshot
from app.sources.mqtt import MqttDataSource


def test_mqtt_source_requires_credentials():
    with pytest.raises(ValueError):
        MqttDataSource(host="", serial="ABC", password="secret")


def test_mqtt_source_parses_message_and_handles_disconnect():
    source = MqttDataSource(
        host="192.168.1.137",
        serial="2WX-TW-TEST001",
        password="dummy-password",
        product_type="897",
    )
    assert source.status_topic == "897/2WX-TW-TEST001/status/current"
    assert source.command_topic == "897/2WX-TW-TEST001/command"

    received: list[DeviceSnapshot] = []
    source._callback = received.append

    msg = SimpleNamespace(
        topic=source.status_topic,
        payload=json.dumps(
            {
                "msg": "CURRENT-STATE",
                "product-state": {
                    "fpwr": "ON",
                    "auto": "ON",
                    "nmod": "OFF",
                    "fnsp": "0003",
                    "hflr": "0092",
                },
            }
        ).encode("utf-8"),
    )
    source._on_message(None, None, msg)
    assert len(received) == 1
    assert received[0].connection_status == "online"
    assert received[0].filter_life_pct == 92
    assert received[0].fan_speed == "3"

    # Malformed JSON must be ignored gracefully
    bad_msg = SimpleNamespace(topic=source.status_topic, payload=b"not-json")
    source._on_message(None, None, bad_msg)
    assert len(received) == 1

    # Disconnect emits offline snapshot while preserving last known telemetry
    source._on_disconnect(None, None, None, 1)
    assert len(received) == 2
    assert received[1].connection_status == "offline"
    assert received[1].filter_life_pct == 92
