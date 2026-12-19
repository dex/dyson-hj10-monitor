from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable

from app.models import DeviceSnapshot

SnapshotCallback = Callable[[DeviceSnapshot], None]


class DataSource(ABC):
    """Abstract interface for device telemetry sources (Mock or Local MQTT)."""

    @abstractmethod
    def start(self, on_snapshot: SnapshotCallback) -> None:
        """Start receiving telemetry and invoke on_snapshot on each update."""

    @abstractmethod
    def stop(self) -> None:
        """Gracefully stop receiving telemetry and release resources."""
