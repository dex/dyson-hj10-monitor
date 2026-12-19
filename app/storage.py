from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.models import DeviceSnapshot

RANGE_DELTAS: dict[str, timedelta] = {
    "1h": timedelta(hours=1),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
}


class TelemetryStore:
    """SQLite persistence layer for Dyson HJ10 telemetry history."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS telemetry_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recorded_at TEXT NOT NULL,
                    power INTEGER,
                    auto_mode INTEGER,
                    night_mode INTEGER,
                    fan_speed TEXT,
                    pm25 INTEGER,
                    pm10 INTEGER,
                    filter_life_pct INTEGER,
                    carbon_filter_life_pct INTEGER,
                    raw_payload TEXT NOT NULL
                )
                """
            )
            # Backwards-compatible migration for existing v1 databases
            existing_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(telemetry_logs)").fetchall()
            }
            if "carbon_filter_life_pct" not in existing_cols:
                conn.execute(
                    "ALTER TABLE telemetry_logs ADD COLUMN carbon_filter_life_pct INTEGER"
                )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_telemetry_recorded_at
                ON telemetry_logs (recorded_at)
                """
            )

    def insert(self, snapshot: DeviceSnapshot) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO telemetry_logs (
                    recorded_at, power, auto_mode, night_mode,
                    fan_speed, pm25, pm10, filter_life_pct,
                    carbon_filter_life_pct, raw_payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot.recorded_at,
                    None if snapshot.power is None else int(snapshot.power),
                    None if snapshot.auto_mode is None else int(snapshot.auto_mode),
                    None if snapshot.night_mode is None else int(snapshot.night_mode),
                    snapshot.fan_speed,
                    snapshot.pm25,
                    snapshot.pm10,
                    snapshot.filter_life_pct,
                    snapshot.carbon_filter_life_pct,
                    snapshot.raw_payload,
                ),
            )

    def query_history(
        self,
        time_range: str = "24h",
        *,
        now: datetime | None = None,
        max_points: int = 500,
    ) -> list[dict[str, Any]]:
        if time_range not in RANGE_DELTAS:
            raise ValueError(f"Unsupported range: {time_range!r}. Expected one of {list(RANGE_DELTAS)}.")

        current_time = now or datetime.now(timezone.utc)
        cutoff = (current_time - RANGE_DELTAS[time_range]).isoformat()

        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT recorded_at, power, auto_mode, night_mode,
                       fan_speed, pm25, pm10, filter_life_pct,
                       carbon_filter_life_pct
                FROM telemetry_logs
                WHERE recorded_at >= ?
                ORDER BY recorded_at ASC
                """,
                (cutoff,),
            ).fetchall()

        if max_points > 0 and len(rows) > max_points:
            step = len(rows) / max_points
            sampled = [rows[int(i * step)] for i in range(max_points - 1)]
            sampled.append(rows[-1])
            rows = sampled

        return [
            {
                "recorded_at": row["recorded_at"],
                "power": None if row["power"] is None else bool(row["power"]),
                "auto_mode": None if row["auto_mode"] is None else bool(row["auto_mode"]),
                "night_mode": None if row["night_mode"] is None else bool(row["night_mode"]),
                "fan_speed": row["fan_speed"],
                "pm25": row["pm25"],
                "pm10": row["pm10"],
                "filter_life_pct": row["filter_life_pct"],
                "carbon_filter_life_pct": row["carbon_filter_life_pct"],
            }
            for row in rows
        ]
