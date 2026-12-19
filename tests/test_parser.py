from app.parser import merge_dyson_payload, parse_fan_speed, parse_optional_int


def test_parse_optional_int_handles_dyson_special_values():
    assert parse_optional_int("0012") == 12
    assert parse_optional_int("0085") == 85
    assert parse_optional_int("INIT") is None
    assert parse_optional_int("OFF") is None
    assert parse_optional_int("FAIL") is None
    assert parse_optional_int(["0010", "0025"]) == 25
    assert parse_optional_int(None) is None


def test_parse_fan_speed():
    assert parse_fan_speed("0004") == "4"
    assert parse_fan_speed("AUTO") == "AUTO"
    assert parse_fan_speed(["0002", "0007"]) == "7"
    assert parse_fan_speed("OFF") is None


def test_merge_state_and_sensor_messages_preserves_fields():
    state_msg = {
        "msg": "CURRENT-STATE",
        "product-state": {
            "fpwr": "ON",
            "auto": "ON",
            "nmod": "OFF",
            "fnsp": "0005",
            "hflr": "0078",
        },
    }
    snap1 = merge_dyson_payload(state_msg, now_iso="2026-12-19T08:00:00+00:00")
    assert snap1.power is True
    assert snap1.auto_mode is True
    assert snap1.night_mode is False
    assert snap1.fan_speed == "5"
    assert snap1.filter_life_pct == 78
    assert snap1.pm25 is None

    sensor_msg = {
        "msg": "ENVIRONMENTAL-CURRENT-SENSOR-DATA",
        "data": {
            "pm25": "0019",
            "pm10": "INIT",
        },
    }
    snap2 = merge_dyson_payload(sensor_msg, previous=snap1, now_iso="2026-12-19T08:00:05+00:00")
    assert snap2.power is True
    assert snap2.filter_life_pct == 78
    assert snap2.pm25 == 19
    assert snap2.pm10 is None


def test_state_change_array_format():
    change_msg = {
        "msg": "STATE-CHANGE",
        "product-state": {
            "fpwr": ["OFF", "ON"],
            "fnsp": ["0002", "0008"],
            "hflr": ["0050", "0049"],
        },
    }
    snap = merge_dyson_payload(change_msg, now_iso="2026-12-19T08:01:00+00:00")
    assert snap.power is True
    assert snap.fan_speed == "8"
    assert snap.filter_life_pct == 49


def test_real_hj10_dual_filter_payload():
    hj10_state = {
        "msg": "CURRENT-STATE",
        "product-state": {
            "auto": "OFF",
            "cflr": "0093",
            "cflt": "CARF",
            "fnsp": "0002",
            "fpwr": "ON",
            "hflr": "0099",
            "hflt": "HSCO",
            "nmod": "OFF",
        },
    }
    snap = merge_dyson_payload(hj10_state, now_iso="2026-12-19T08:42:44+00:00")
    assert snap.filter_life_pct == 99
    assert snap.carbon_filter_life_pct == 93
    assert snap.fan_speed == "2"
