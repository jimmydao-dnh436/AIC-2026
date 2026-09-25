# tests/test_traffic_router.py — Unit test cho _resolve_traffic_filter() và TRAFFIC_MIN_FIELD_MAP
# trong app/handler/router.py (tính năng Traffic Analytics). Import THẲNG hàm thật từ router (không
# AST-extract như bản nháp trước đó trong phiên làm việc) vì conftest.py đã stub sẵn torch/... nên
# `import app.handler.router` chạy được không cần model ML thật hay kết nối DB thật (router chỉ
# định nghĩa FastAPI routes ở mức module, không kết nối gì khi import).
from app.handler.router import TRAFFIC_MIN_FIELD_MAP, _resolve_traffic_filter


def test_valid_input_maps_frontend_names_to_payload_fields():
    raw = {"min_car_count": 3, "min_road_ratio": 0.4}
    resolved = _resolve_traffic_filter(raw)
    assert resolved == {"det_car_count": 3.0, "seg_road": 0.4}


def test_all_known_min_fields_resolve_to_distinct_payload_fields():
    raw = {k: 1 for k in TRAFFIC_MIN_FIELD_MAP}
    resolved = _resolve_traffic_filter(raw)
    assert set(resolved.keys()) == set(TRAFFIC_MIN_FIELD_MAP.values())
    assert all(v == 1.0 for v in resolved.values())


def test_empty_or_none_values_are_dropped():
    raw = {"min_car_count": 3, "min_person_count": "", "min_bus_count": None}
    resolved = _resolve_traffic_filter(raw)
    assert resolved == {"det_car_count": 3.0}


def test_empty_dict_returns_none():
    assert _resolve_traffic_filter({}) is None


def test_none_input_returns_none():
    assert _resolve_traffic_filter(None) is None


def test_non_dict_input_returns_none():
    assert _resolve_traffic_filter("not-a-dict") is None
    assert _resolve_traffic_filter(["min_car_count", 3]) is None


def test_invalid_numeric_string_is_dropped_not_crashed():
    raw = {"min_car_count": "abc", "min_person_count": 2}
    resolved = _resolve_traffic_filter(raw)
    assert resolved == {"det_person_count": 2.0}


def test_unknown_key_is_dropped():
    raw = {"min_unicorn_count": 5, "min_car_count": 1}
    resolved = _resolve_traffic_filter(raw)
    assert resolved == {"det_car_count": 1.0}


def test_already_real_payload_field_name_passes_through():
    # Nếu 1 caller nào đó (vd script test) truyền thẳng tên field Qdrant thật thay vì tên
    # "min_*" phía frontend, _resolve_traffic_filter vẫn chấp nhận (không map lại, không drop).
    raw = {"det_car_count": 4, "vehicle_count": 10}
    resolved = _resolve_traffic_filter(raw)
    assert resolved == {"det_car_count": 4.0, "vehicle_count": 10.0}


def test_result_where_everything_dropped_returns_none():
    raw = {"min_car_count": "", "min_person_count": None}
    assert _resolve_traffic_filter(raw) is None
