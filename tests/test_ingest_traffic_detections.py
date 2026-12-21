# tests/test_ingest_traffic_detections.py — Test các hàm parsing/transform thuần (không cần
# Qdrant/MongoDB thật) trong scripts/ingest_traffic_detections.py, bằng 1 file parquet tổng hợp
# (synthetic) mô phỏng đúng schema thật: 1 dòng hợp lệ + 1 dòng detections_json bị lỗi cố ý, để
# xác nhận script KHÔNG crash cả batch khi 1 dòng lỗi (yêu cầu ghi rõ trong docstring build_mongo_doc).
import json
import uuid

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from scripts.ingest_traffic_detections import (
    LEAN_QDRANT_FLOAT_FIELDS,
    LEAN_QDRANT_INT_FIELDS,
    build_lean_qdrant_fields,
    build_mongo_doc,
    generate_point_id,
    load_all_parquet,
)


@pytest.fixture
def synthetic_parquet_dir(tmp_path):
    """1 file Video_001_metadata.parquet với 2 dòng: 1 dòng detections_json hợp lệ, 1 dòng cố ý
    hỏng (chuỗi JSON không parse được) - mô phỏng dữ liệu thật không hoàn hảo 100%."""
    rows = {
        "video_id": ["N001-V001", "N001-V001"],
        "frame_idx": [100, 200],
        "timestamp_s": [4.0, 8.0],
        "det_car_count": [3, 0],
        "det_person_count": [1, 2],
        "det_motorcycle_count": [0, 5],
        "det_bus_count": [0, 0],
        "det_truck_count": [1, 0],
        "det_bicycle_count": [0, 0],
        "vehicle_count": [4, 5],
        "seg_road": [0.55, 0.10],
        "seg_vehicle_ratio": [0.12, 0.02],
        "traffic_density_proxy": [0.31, None],  # cố ý None để test fallback về 0.0
        "detections_json": [
            json.dumps([{"class": "car", "bbox": [0.1, 0.2, 0.3, 0.4], "confidence": 0.9}]),
            "{not-valid-json",  # dòng lỗi cố ý
        ],
        "object_counts_json": [json.dumps({"car": 3}), json.dumps({"car": 0})],
    }
    table = pa.table(rows)
    path = tmp_path / "Video_001_metadata.parquet"
    pq.write_table(table, path)
    return str(tmp_path)


def test_load_all_parquet_reads_all_rows(synthetic_parquet_dir):
    rows = load_all_parquet(synthetic_parquet_dir)
    assert len(rows) == 2
    assert {r["frame_idx"] for r in rows} == {100, 200}


def test_load_all_parquet_respects_video_prefix_filter(synthetic_parquet_dir):
    rows = load_all_parquet(synthetic_parquet_dir, video_prefix="N002")
    assert rows == []


def test_load_all_parquet_raises_when_no_files_match(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_all_parquet(str(tmp_path))


def test_generate_point_id_matches_manual_uuid5_and_is_deterministic():
    pid = generate_point_id("N001-V001", 100)
    expected = str(uuid.uuid5(uuid.NAMESPACE_DNS, "N001-V001_100"))
    assert pid == expected
    assert generate_point_id("N001-V001", 100) == pid  # deterministic qua nhiều lần gọi


def test_generate_point_id_differs_for_different_frames():
    assert generate_point_id("N001-V001", 100) != generate_point_id("N001-V001", 200)


def test_build_lean_qdrant_fields_includes_has_traffic_data_flag(synthetic_parquet_dir):
    rows = load_all_parquet(synthetic_parquet_dir)
    row = next(r for r in rows if r["frame_idx"] == 100)
    fields = build_lean_qdrant_fields(row)
    assert fields["has_traffic_data"] is True
    assert fields["det_car_count"] == 3
    assert fields["seg_road"] == pytest.approx(0.55)
    assert set(LEAN_QDRANT_INT_FIELDS) <= set(fields.keys())
    assert set(LEAN_QDRANT_FLOAT_FIELDS) <= set(fields.keys())


def test_build_lean_qdrant_fields_defaults_none_to_zero(synthetic_parquet_dir):
    rows = load_all_parquet(synthetic_parquet_dir)
    row = next(r for r in rows if r["frame_idx"] == 200)
    fields = build_lean_qdrant_fields(row)
    assert fields["traffic_density_proxy"] == 0.0  # None -> 0.0, không crash


def test_build_mongo_doc_renames_frame_idx_to_frame_id_and_parses_detections(synthetic_parquet_dir):
    rows = load_all_parquet(synthetic_parquet_dir)
    row = next(r for r in rows if r["frame_idx"] == 100)
    doc, parse_ok = build_mongo_doc(row, include_raw_json=False)
    assert parse_ok is True
    assert doc["frame_id"] == 100
    assert "frame_idx" not in doc
    assert doc["detections"] == [{"class": "car", "bbox": [0.1, 0.2, 0.3, 0.4], "confidence": 0.9}]
    # Mặc định include_raw_json=False -> không giữ lại chuỗi JSON thô trong doc (đỡ nặng Mongo).
    assert "detections_json" not in doc
    assert "object_counts_json" not in doc


def test_build_mongo_doc_handles_malformed_json_gracefully(synthetic_parquet_dir):
    # Đây là hành vi CỐT LÕI cần test: 1 dòng detections_json hỏng KHÔNG được làm crash cả batch,
    # và phải được BÁO CÁO qua parse_ok=False (để script đếm và in ra, không âm thầm bỏ qua).
    rows = load_all_parquet(synthetic_parquet_dir)
    row = next(r for r in rows if r["frame_idx"] == 200)
    doc, parse_ok = build_mongo_doc(row, include_raw_json=False)
    assert parse_ok is False
    assert doc["detections"] == []
    assert doc["frame_id"] == 200  # phần còn lại của doc vẫn được dựng bình thường


def test_build_mongo_doc_keeps_raw_json_when_requested(synthetic_parquet_dir):
    rows = load_all_parquet(synthetic_parquet_dir)
    row = next(r for r in rows if r["frame_idx"] == 100)
    doc, _ = build_mongo_doc(row, include_raw_json=True)
    assert doc["detections_json"] is not None
    assert doc["object_counts_json"] is not None
