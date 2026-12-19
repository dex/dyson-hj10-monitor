from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    data_source: str = "mock"
    dyson_ip: str = ""
    dyson_serial: str = ""
    dyson_mqtt_password: str = field(default="", repr=False)
    dyson_product_type: str = "897"
    db_path: Path = Path("data/telemetry.db")
    sample_interval_seconds: int = 60
    app_host: str = "127.0.0.1"
    app_port: int = 8000

    @classmethod
    def from_env(cls, env_file: str | Path | None = ".env") -> Settings:
        if env_file:
            load_dotenv(env_file, override=False)

        data_source = os.getenv("DATA_SOURCE", "mock").strip().lower()
        if data_source not in {"mock", "mqtt"}:
            raise ValueError(f"Unsupported DATA_SOURCE: {data_source!r}. Use 'mock' or 'mqtt'.")

        return cls(
            data_source=data_source,
            dyson_ip=os.getenv("DYSON_IP", "").strip(),
            dyson_serial=os.getenv("DYSON_SERIAL", "").strip(),
            dyson_mqtt_password=os.getenv("DYSON_MQTT_PASSWORD", ""),
            dyson_product_type=os.getenv("DYSON_PRODUCT_TYPE", "897").strip(),
            db_path=Path(os.getenv("DB_PATH", "data/telemetry.db")),
            sample_interval_seconds=int(os.getenv("SAMPLE_INTERVAL_SECONDS", "60")),
            app_host=os.getenv("APP_HOST", "127.0.0.1").strip(),
            app_port=int(os.getenv("APP_PORT", "8000")),
        )
