from datetime import datetime, timedelta, timezone

import pytest

from app.models import DeviceSnapshot
from app.storage import TelemetryStore


def test_insert_and_query_history_filters_by_range(tmp_path):
    store = TelemetryStore(tmp_path / "test.db")
    now = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)

    old_snap = DeviceSnapshot(
        recorded_at=(now - timedelta(hours=5)).isoformat(),
        connection_status="mock",
        power=True,
        fan_speed="3",
        pm25=18,
        pm10=25,
        filter_life_pct=80,
    )
    recent_snap = DeviceSnapshot(
        recorded_at=(now - timedelta(minutes=10)).isoformat(),
        connection_status="mock",
        power=True,
        fan_speed="5",
        pm25=32,
        pm10=40,
        filter_life_pct=79,
    )
    store.insert(old_snap)
    store.insert(recent_snap)

    one_hour = store.query_history("1h", now=now)
    assert len(one_hour) == 1
    assert one_hour[0]["pm25"] == 32
    assert one_hour[0]["filter_life_pct"] == 79

    day = store.query_history("24h", now=now)
    assert len(day) == 2
    assert [row["pm25"] for row in day] == [18, 32]


def test_query_history_rejects_invalid_range(tmp_path):
    store = TelemetryStore(tmp_path / "test.db")
    with pytest.raises(ValueError):
        store.query_history("30d")


def test_query_history_downsamples_large_dataset(tmp_path):
    store = TelemetryStore(tmp_path / "downsample.db")
    now = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
    for i in range(120):
        store.insert(
            DeviceSnapshot(
                recorded_at=(now - timedelta(minutes=120 - i)).isoformat(),
                connection_status="online",
                pm25=i,
            )
        )

    sampled = store.query_history("24h", now=now, max_points=20)
    assert len(sampled) == 20
    # Always preserves first and latest data points
    assert sampled[0]["pm25"] == 0
    assert sampled[-1]["pm25"] == 119


def test_migration_adds_carbon_filter_column_to_legacy_db(tmp_path):
    import sqlite3

    db_file = tmp_path / "legacy.db"
    # Create an old v1 table without carbon_filter_life_pct
    with sqlite3.connect(db_file) as conn:
        conn.execute(
            """
            CREATE TABLE telemetry_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recorded_at TEXT NOT NULL,
                power INTEGER,
                auto_mode INTEGER,
                night_mode INTEGER,
                fan_speed TEXT,
                pm25 INTEGER,
                pm10 INTEGER,
                filter_life_pct INTEGER,
                raw_payload TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO telemetry_logs (recorded_at, power, pm25, filter_life_pct, raw_payload)
            VALUES (?, 1, 20, 99, '{}')
            """,
            ("2026-12-19T11:30:00+00:00",),
        )

    store = TelemetryStore(db_file)
    now = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
    store.insert(
        DeviceSnapshot(
            recorded_at="2026-12-19T11:50:00+00:00",
            connection_status="online",
            power=True,
            pm25=45,
            filter_life_pct=99,
            carbon_filter_life_pct=93,
        )
    )

    rows = store.query_history("1h", now=now)
    assert len(rows) == 2
    assert rows[0]["pm25"] == 20
    assert rows[0]["carbon_filter_life_pct"] is None
    assert rows[1]["pm25"] == 45
    assert rows[1]["carbon_filter_life_pct"] == 93
