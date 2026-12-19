from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from typing import Any

import paho.mqtt.client as mqtt

from app.models import DeviceSnapshot
from app.parser import merge_dyson_payload
from app.sources.base import DataSource, SnapshotCallback

logger = logging.getLogger(__name__)


class MqttDataSource(DataSource):
    """Read-only local LAN MQTT adapter for Dyson HJ10 (ProductType 897)."""

    def __init__(
        self,
        *,
        host: str,
        serial: str,
        password: str,
        product_type: str = "897",
        port: int = 1883,
        poll_interval_seconds: float = 30.0,
    ) -> None:
        if not host or not serial or not password:
            raise ValueError(
                "MQTT mode requires DYSON_IP, DYSON_SERIAL, and DYSON_MQTT_PASSWORD in .env."
            )
        self.host = host
        self.serial = serial
        self._password = password
        self.product_type = product_type
        self.port = port
        self.poll_interval_seconds = max(5.0, poll_interval_seconds)

        self.status_topic = f"{self.product_type}/{self.serial}/status/current"
        self.command_topic = f"{self.product_type}/{self.serial}/command"

        self._callback: SnapshotCallback | None = None
        self._last_snapshot: DeviceSnapshot | None = None
        self._stop_event = threading.Event()
        self._poll_thread: threading.Thread | None = None
        self._client = self._create_client()

    def _create_client(self) -> mqtt.Client:
        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            protocol=mqtt.MQTTv311,
        )
        client.username_pw_set(self.serial, self._password)
        client.reconnect_delay_set(min_delay=2, max_delay=30)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        return client

    def _request_read_only_telemetry(self) -> None:
        """Send strictly read-only status/sensor queries to the Dyson device."""
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for msg_type in (
            "REQUEST-CURRENT-STATE",
            "REQUEST-PRODUCT-ENVIRONMENT-CURRENT-SENSOR-DATA",
        ):
            payload = json.dumps({"msg": msg_type, "time": now_iso})
            self._client.publish(self.command_topic, payload)

    def _on_connect(
        self,
        client: mqtt.Client,
        _userdata: Any,
        _flags: Any,
        reason_code: Any,
        _properties: Any = None,
    ) -> None:
        if reason_code == 0 or getattr(reason_code, "is_failure", False) is False:
            logger.info("Connected to Dyson local MQTT at %s:%s", self.host, self.port)
            client.subscribe(self.status_topic)
            self._request_read_only_telemetry()
        else:
            logger.warning("Failed to connect to Dyson local MQTT: %s", reason_code)

    def _on_disconnect(
        self,
        _client: mqtt.Client,
        _userdata: Any,
        _disconnect_flags: Any,
        reason_code: Any,
        _properties: Any = None,
    ) -> None:
        logger.warning("Disconnected from Dyson local MQTT: %s", reason_code)
        if self._callback is not None:
            offline_snap = self._build_offline_snapshot()
            self._last_snapshot = offline_snap
            self._callback(offline_snap)

    def _build_offline_snapshot(self) -> DeviceSnapshot:
        prev = self._last_snapshot
        return DeviceSnapshot(
            recorded_at=datetime.now(timezone.utc).isoformat(),
            connection_status="offline",
            power=prev.power if prev else None,
            auto_mode=prev.auto_mode if prev else None,
            night_mode=prev.night_mode if prev else None,
            fan_speed=prev.fan_speed if prev else None,
            pm25=prev.pm25 if prev else None,
            pm10=prev.pm10 if prev else None,
            filter_life_pct=prev.filter_life_pct if prev else None,
            carbon_filter_life_pct=prev.carbon_filter_life_pct if prev else None,
            raw_payload="{}",
        )

    def _on_message(
        self,
        _client: mqtt.Client,
        _userdata: Any,
        msg: mqtt.MQTTMessage,
    ) -> None:
        try:
            raw_text = msg.payload.decode("utf-8", errors="replace")
            payload = json.loads(raw_text)
        except json.JSONDecodeError:
            logger.warning("Ignoring non-JSON MQTT payload on %s", msg.topic)
            return

        if not isinstance(payload, dict):
            return

        snapshot = merge_dyson_payload(
            payload,
            previous=self._last_snapshot,
            connection_status="online",
        )
        self._last_snapshot = snapshot
        if self._callback is not None:
            self._callback(snapshot)

    def start(self, on_snapshot: SnapshotCallback) -> None:
        self._callback = on_snapshot
        self._stop_event.clear()

        # Use connect_async so web app starts even if the purifier is temporarily offline
        self._client.connect_async(self.host, self.port, keepalive=60)
        self._client.loop_start()

        def _poll_loop() -> None:
            while not self._stop_event.wait(self.poll_interval_seconds):
                if self._client.is_connected():
                    self._request_read_only_telemetry()

        self._poll_thread = threading.Thread(target=_poll_loop, name="dyson-mqtt-poll", daemon=True)
        self._poll_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._poll_thread and self._poll_thread.is_alive():
            self._poll_thread.join(timeout=2.0)
        try:
            self._client.disconnect()
        except Exception:
            pass
        self._client.loop_stop()
