from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.models import DeviceSnapshot

_INVALID_SENSOR_VALUES = {"", "INIT", "OFF", "FAIL", "NONE", "INV"}


def _unwrap_state_value(value: Any) -> Any:
    """Dyson STATE-CHANGE messages send [old, new]; return the latest value."""
    if isinstance(value, list) and len(value) == 2:
        return value[1]
    return value


def parse_optional_int(value: Any) -> int | None:
    """Safely parse Dyson integer strings (e.g. '0012', '0085') while ignoring INIT/OFF/FAIL."""
    raw = _unwrap_state_value(value)
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    text = str(raw).strip().upper()
    if text in _INVALID_SENSOR_VALUES:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def parse_optional_bool(value: Any) -> bool | None:
    """Parse Dyson ON/OFF flags into bool."""
    raw = _unwrap_state_value(value)
    if raw is None:
        return None
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().upper()
    if text in {"ON", "1", "TRUE"}:
        return True
    if text in {"OFF", "0", "FALSE"}:
        return False
    return None


def parse_fan_speed(value: Any) -> str | None:
    """Normalize fan speed string (e.g. '0004' -> '4', 'AUTO' -> 'AUTO')."""
    raw = _unwrap_state_value(value)
    if raw is None:
        return None
    text = str(raw).strip().upper()
    if text in _INVALID_SENSOR_VALUES:
        return None
    if text == "AUTO":
        return "AUTO"
    try:
        return str(int(text))
    except ValueError:
        return text


def _extract_hepa_filter_life_pct(product_state: dict[str, Any]) -> int | None:
    """Extract HEPA filter life percentage (`hflr`, with legacy `filf` fallback)."""
    pct = parse_optional_int(product_state.get("hflr"))
    if pct is not None:
        return max(0, min(100, pct))
    # Legacy fallback: filf is remaining hours out of ~4300h
    hours = parse_optional_int(product_state.get("filf"))
    if hours is not None:
        return max(0, min(100, round(hours / 4300 * 100)))
    return None


def _extract_carbon_filter_life_pct(product_state: dict[str, Any]) -> int | None:
    """Extract carbon filter life percentage (`cflr`)."""
    pct = parse_optional_int(product_state.get("cflr"))
    if pct is not None:
        return max(0, min(100, pct))
    return None


def merge_dyson_payload(
    payload: dict[str, Any],
    previous: DeviceSnapshot | None = None,
    *,
    connection_status: str = "online",
    now_iso: str | None = None,
) -> DeviceSnapshot:
    """Merge a Dyson MQTT JSON message into the latest DeviceSnapshot.

    Supports both `CURRENT-STATE` / `STATE-CHANGE` (product-state) and
    `ENVIRONMENTAL-CURRENT-SENSOR-DATA` (data) messages without losing fields
    from the other message type.
    """
    recorded_at = now_iso or datetime.now(timezone.utc).isoformat()
    product_state: dict[str, Any] = payload.get("product-state") or {}
    sensor_data: dict[str, Any] = payload.get("data") or {}

    power = (
        parse_optional_bool(product_state.get("fpwr"))
        if "fpwr" in product_state
        else (
            parse_optional_bool(product_state.get("fmod"))
            if "fmod" in product_state and str(_unwrap_state_value(product_state.get("fmod"))).upper() in {"ON", "OFF"}
            else (previous.power if previous else None)
        )
    )

    if "auto" in product_state:
        auto_mode = parse_optional_bool(product_state.get("auto"))
    elif "fmod" in product_state:
        fmod = str(_unwrap_state_value(product_state.get("fmod"))).upper()
        auto_mode = True if fmod == "AUTO" else (False if fmod in {"FAN", "OFF"} else (previous.auto_mode if previous else None))
    else:
        auto_mode = previous.auto_mode if previous else None

    night_mode = (
        parse_optional_bool(product_state.get("nmod"))
        if "nmod" in product_state
        else (previous.night_mode if previous else None)
    )

    fan_speed = (
        parse_fan_speed(product_state.get("fnsp"))
        if "fnsp" in product_state
        else (previous.fan_speed if previous else None)
    )

    # Sensor keys: pm25 / p25r (PM2.5), pm10 / p10r (PM10)
    pm25_raw = sensor_data.get("pm25", sensor_data.get("p25r"))
    pm25 = (
        parse_optional_int(pm25_raw)
        if ("pm25" in sensor_data or "p25r" in sensor_data)
        else (previous.pm25 if previous else None)
    )

    pm10_raw = sensor_data.get("pm10", sensor_data.get("p10r"))
    pm10 = (
        parse_optional_int(pm10_raw)
        if ("pm10" in sensor_data or "p10r" in sensor_data)
        else (previous.pm10 if previous else None)
    )

    filter_life_pct = (
        _extract_hepa_filter_life_pct(product_state)
        if any(k in product_state for k in ("hflr", "filf"))
        else (previous.filter_life_pct if previous else None)
    )

    carbon_filter_life_pct = (
        _extract_carbon_filter_life_pct(product_state)
        if "cflr" in product_state
        else (previous.carbon_filter_life_pct if previous else None)
    )

    return DeviceSnapshot(
        recorded_at=recorded_at,
        connection_status=connection_status,
        power=power,
        auto_mode=auto_mode,
        night_mode=night_mode,
        fan_speed=fan_speed,
        pm25=pm25,
        pm10=pm10,
        filter_life_pct=filter_life_pct,
        carbon_filter_life_pct=carbon_filter_life_pct,
        raw_payload=json.dumps(payload, ensure_ascii=False),
    )
