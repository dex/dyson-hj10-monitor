from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.models import DeviceSnapshot
from app.sources.base import DataSource, SnapshotCallback


class StubDataSource(DataSource):
    def __init__(self, snapshot: DeviceSnapshot | None = None) -> None:
        self._snapshot = snapshot
        self.started = False
        self.stopped = False

    def start(self, on_snapshot: SnapshotCallback) -> None:
        self.started = True
        if self._snapshot is not None:
            on_snapshot(self._snapshot)

    def stop(self) -> None:
        self.stopped = True


def test_api_endpoints_with_stub_source(tmp_path):
    snap = DeviceSnapshot(
        recorded_at="2026-12-19T08:00:00+00:00",
        connection_status="mock",
        power=True,
        auto_mode=True,
        night_mode=False,
        fan_speed="4",
        pm25=21,
        pm10=30,
        filter_life_pct=18,
    )
    settings = Settings(
        data_source="mock",
        db_path=tmp_path / "api.db",
        sample_interval_seconds=60,
    )
    source = StubDataSource(snap)
    app = create_app(settings=settings, source=source)

    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "data_source": "mock"}

        current = client.get("/api/current")
        assert current.status_code == 200
        body = current.json()
        assert body["pm25"] == 21
        assert body["filter_life_pct"] == 18
        assert "raw_payload" not in body

        history = client.get("/api/history?range=24h")
        assert history.status_code == 200
        assert len(history.json()["items"]) == 1

        bad = client.get("/api/history?range=999d")
        assert bad.status_code == 400

        index = client.get("/")
        assert index.status_code == 200
        assert "Dyson HJ10" in index.text

    assert source.started is True
    assert source.stopped is True


def test_password_not_exposed_in_settings_repr():
    settings = Settings(dyson_mqtt_password="super-secret-password")
    assert "super-secret-password" not in repr(settings)


def test_monitor_service_persists_sensor_after_state_and_skips_offline(tmp_path):
    from datetime import datetime, timezone

    from app.main import MonitorService
    from app.storage import TelemetryStore

    store = TelemetryStore(tmp_path / "service.db")
    service = MonitorService(store, sample_interval_seconds=60)
    now_iso = datetime.now(timezone.utc).isoformat()

    # 1. Offline snapshot must NOT be stored
    service.handle_snapshot(
        DeviceSnapshot(recorded_at=now_iso, connection_status="offline", pm25=None)
    )
    assert len(store.query_history("1h")) == 0

    # 2. Initial CURRENT-STATE without PM2.5 arrives first
    service.handle_snapshot(
        DeviceSnapshot(recorded_at=now_iso, connection_status="online", power=True, pm25=None)
    )
    # 3. Sensor data arrives 30ms later -> must bypass 60s throttle so PM2.5 is recorded
    service.handle_snapshot(
        DeviceSnapshot(recorded_at=now_iso, connection_status="online", power=True, pm25=62)
    )
    # 4. Immediate duplicate sensor snapshot -> throttled
    service.handle_snapshot(
        DeviceSnapshot(recorded_at=now_iso, connection_status="online", power=True, pm25=63)
    )

    rows = store.query_history("1h")
    assert len(rows) == 2
    assert rows[-1]["pm25"] == 62
