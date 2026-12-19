from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse

from app.config import Settings
from app.models import DeviceSnapshot
from app.sources.base import DataSource
from app.sources.mock import MockDataSource
from app.sources.mqtt import MqttDataSource
from app.storage import RANGE_DELTAS, TelemetryStore

STATIC_DIR = Path(__file__).parent / "static"


class MonitorService:
    """Coordinates live snapshots, throttled SQLite writes, and SSE subscribers."""

    def __init__(self, store: TelemetryStore, sample_interval_seconds: int = 60) -> None:
        self.store = store
        self.sample_interval_seconds = max(1, sample_interval_seconds)
        self._latest: DeviceSnapshot | None = None
        self._last_saved_monotonic: float | None = None
        self._last_saved_has_sensor: bool = False
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    @property
    def latest(self) -> DeviceSnapshot | None:
        return self._latest

    def handle_snapshot(self, snapshot: DeviceSnapshot) -> None:
        """Called from DataSource worker thread whenever a new snapshot arrives."""
        self._latest = snapshot

        if snapshot.connection_status != "offline":
            now_mono = time.monotonic()
            has_sensor = snapshot.pm25 is not None or snapshot.pm10 is not None
            interval_elapsed = (
                self._last_saved_monotonic is None
                or (now_mono - self._last_saved_monotonic) >= self.sample_interval_seconds
            )
            # If the previous saved record lacked sensor data (e.g. initial CURRENT-STATE
            # arrived milliseconds before ENVIRONMENTAL-CURRENT-SENSOR-DATA), persist
            # immediately once sensor values arrive.
            sensor_just_arrived = has_sensor and not self._last_saved_has_sensor
            if interval_elapsed or sensor_just_arrived:
                self.store.insert(snapshot)
                self._last_saved_monotonic = now_mono
                self._last_saved_has_sensor = has_sensor

        payload = snapshot.to_public_dict()
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._broadcast, payload)

    def _broadcast(self, payload: dict[str, Any]) -> None:
        for queue in list(self._subscribers):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(payload)
            except asyncio.QueueFull:
                pass

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=16)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    def current_payload(self) -> dict[str, Any]:
        if self._latest is not None:
            return self._latest.to_public_dict()
        return DeviceSnapshot(
            recorded_at=datetime.now(timezone.utc).isoformat(),
            connection_status="offline",
        ).to_public_dict()


def _build_data_source(settings: Settings) -> DataSource:
    if settings.data_source == "mock":
        return MockDataSource()
    return MqttDataSource(
        host=settings.dyson_ip,
        serial=settings.dyson_serial,
        password=settings.dyson_mqtt_password,
        product_type=settings.dyson_product_type,
    )


def create_app(
    settings: Settings | None = None,
    source: DataSource | None = None,
) -> FastAPI:
    cfg = settings or Settings.from_env()
    store = TelemetryStore(cfg.db_path)
    service = MonitorService(store, sample_interval_seconds=cfg.sample_interval_seconds)
    data_source = source or _build_data_source(cfg)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        service.bind_loop(asyncio.get_running_loop())
        data_source.start(service.handle_snapshot)
        try:
            yield
        finally:
            data_source.stop()

    app = FastAPI(title="Dyson HJ10 Monitor", version="0.1.0", lifespan=lifespan)
    app.state.settings = cfg
    app.state.service = service
    app.state.store = store

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "data_source": cfg.data_source}

    @app.get("/api/current")
    async def current() -> dict[str, Any]:
        return service.current_payload()

    @app.get("/api/history")
    async def history(
        range_param: str = Query("24h", alias="range"),
    ) -> dict[str, Any]:
        if range_param not in RANGE_DELTAS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid range '{range_param}'. Choose from: {', '.join(RANGE_DELTAS)}",
            )
        return {
            "range": range_param,
            "items": store.query_history(range_param),
        }

    @app.get("/api/stream")
    async def stream() -> StreamingResponse:
        queue = service.subscribe()

        async def event_generator() -> AsyncIterator[str]:
            try:
                # Send current snapshot immediately on connect
                initial = json.dumps(service.current_payload(), ensure_ascii=False)
                yield f"data: {initial}\n\n"
                while True:
                    try:
                        payload = await asyncio.wait_for(queue.get(), timeout=15.0)
                        yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
            finally:
                service.unsubscribe(queue)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )

    return app


app = create_app()
