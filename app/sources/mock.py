from __future__ import annotations

import random
import threading
from datetime import datetime, timezone

from app.models import DeviceSnapshot
from app.parser import merge_dyson_payload
from app.sources.base import DataSource, SnapshotCallback


class MockDataSource(DataSource):
    """Simulates a Dyson HJ10 purifier emitting realistic telemetry over time."""

    def __init__(
        self,
        interval_seconds: float = 3.0,
        initial_filter_life: int = 76,
        initial_carbon_filter_life: int = 68,
    ) -> None:
        self._interval_seconds = interval_seconds
        self._filter_life = initial_filter_life
        self._carbon_filter_life = initial_carbon_filter_life
        self._pm25 = 14
        self._pm10 = 22
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_snapshot: DeviceSnapshot | None = None

    def _next_snapshot(self) -> DeviceSnapshot:
        # Random walk for realistic indoor PM2.5 / PM10 changes
        self._pm25 = max(2, min(120, self._pm25 + random.randint(-3, 4)))
        self._pm10 = max(self._pm25 + 2, min(160, self._pm10 + random.randint(-4, 5)))

        # Auto-mode fan speed scales with PM2.5
        if self._pm25 <= 12:
            fan_speed = "0002"
        elif self._pm25 <= 35:
            fan_speed = "0004"
        elif self._pm25 <= 55:
            fan_speed = "0007"
        else:
            fan_speed = "0010"

        simulated_payload = {
            "msg": "MOCK-TELEMETRY",
            "time": datetime.now(timezone.utc).isoformat(),
            "product-state": {
                "fpwr": "ON",
                "auto": "ON",
                "nmod": "OFF",
                "fnsp": fan_speed,
                "hflr": f"{self._filter_life:04d}",
                "cflr": f"{self._carbon_filter_life:04d}",
            },
            "data": {
                "pm25": f"{self._pm25:04d}",
                "pm10": f"{self._pm10:04d}",
            },
        }
        snapshot = merge_dyson_payload(
            simulated_payload,
            previous=self._last_snapshot,
            connection_status="mock",
        )
        self._last_snapshot = snapshot
        return snapshot

    def start(self, on_snapshot: SnapshotCallback) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _run() -> None:
            while not self._stop_event.is_set():
                snapshot = self._next_snapshot()
                on_snapshot(snapshot)
                self._stop_event.wait(self._interval_seconds)

        self._thread = threading.Thread(target=_run, name="mock-hj10-source", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
