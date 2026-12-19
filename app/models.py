from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class DeviceSnapshot:
    """Normalized state snapshot of a Dyson HJ10 purifier."""

    recorded_at: str
    connection_status: str  # "online" | "offline" | "mock"
    power: bool | None = None
    auto_mode: bool | None = None
    night_mode: bool | None = None
    fan_speed: str | None = None
    pm25: int | None = None
    pm10: int | None = None
    filter_life_pct: int | None = None
    carbon_filter_life_pct: int | None = None
    raw_payload: str = "{}"

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize snapshot for API / SSE responses (omitting raw_payload)."""
        data = asdict(self)
        data.pop("raw_payload", None)
        return data
