# tests/test_integration_live.py — Integration test CHẠY THẬT qua HTTP với server FastAPI +
# Qdrant + MongoDB thật đang chạy (KHÔNG dùng fakes/mocks như các file test_*.py khác trong thư
# mục này). Claude KHÔNG THỂ tự chạy file này trong phiên làm việc này (không có quyền truy cập
# curl/HTTP tới server thật trên máy bạn - xem báo cáo cuối cùng của Claude để biết chi tiết) - BẠN
# cần tự chạy và dán lại output cho Claude nếu có test FAIL bất ngờ.
#
# CÁCH CHẠY (sau khi `uvicorn app.main:app` hoặc tương đương đang chạy, mặc định cổng 8000):
#   pip install pytest requests --break-system-packages   (nếu chưa có)
#   python -m pytest tests/test_integration_live.py -v
#
# Có thể trỏ BASE_URL khác:
#   AIC_BASE_URL=http://localhost:8000 python -m pytest tests/test_integration_live.py -v
#
# AN TOÀN DỮ LIỆU: mặc định KHÔNG chạy test ghi dữ liệu (/api/index). Chỉ bật bằng:
#   AIC_INTEGRATION_ALLOW_WRITE=1 python -m pytest tests/test_integration_live.py -v
# (xem cảnh báo đầy đủ trong scripts/smoke_test_curl.sh - cùng lý do: idx test có thể trùng idx
# thật vì không endpoint nào lộ ra "idx lớn nhất hiện tại" để chọn 1 giá trị chắc chắn an toàn.)
#
# Toàn bộ module tự SKIP (không FAIL) nếu không kết nối được BASE_URL, để không làm hỏng lần chạy
# `pytest tests/` bình thường (offline, dùng fakes) khi không có server thật đang chạy.
import os

import pytest

requests = pytest.importorskip("requests")

BASE_URL = os.environ.get("AIC_BASE_URL", "http://localhost:8000")
ALLOW_WRITE = os.environ.get("AIC_INTEGRATION_ALLOW_WRITE") == "1"
TIMEOUT = 30


def _server_reachable() -> bool:
    try:
        r = requests.get(f"{BASE_URL}/api/health", timeout=5)
        return r.status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _server_reachable(),
    reason=f"Không kết nối được server thật tại {BASE_URL} - chạy file này TRÊN MÁY BẠN với server "
           f"đang chạy (xem docstring đầu file), không phải trong sandbox của Claude.",
)


def _get(path, **params):
    r = requests.get(f"{BASE_URL}{path}", params=params, timeout=TIMEOUT)
    return r.status_code, r.json()


def _post(path, body):
    r = requests.post(f"{BASE_URL}{path}", json=body, timeout=TIMEOUT)
    return r.status_code, r.json()


# ── 1. Health & Utility ──────────────────────────────────────────────────────────────────────

def test_health_ok():
    code, d = _get("/api/health")
    assert code == 200
    assert d.get("ok") is True
    assert d.get("active_model") in ("beit3", "clip", "jina", None) or isinstance(d.get("active_model"), str)


def test_list_videos_returns_nonempty_list():
    code, d = _get("/api/videos")
    assert code == 200 and d.get("ok") is True
    assert isinstance(d.get("video_ids"), list)
    assert len(d["video_ids"]) > 0, "Danh sách video rỗng - kiểm tra lại dữ liệu đã nạp vào Qdrant/Mongo chưa."


@pytest.fixture(scope="module")
def sample_video_id():
    _, d = _get("/api/videos")
    ids = d.get("video_ids") or []
    if not ids:
        pytest.skip("Không có video nào để lấy sample_video_id.")
    return ids[0]


# ── 2. KIS: hybrid / OCR-only / ASR-only mode auto-detection ────────────────────────────────

def test_search_hybrid_text_query_returns_results_shape():
    code, d = _post("/api/search", {
        "mode": "text", "task_type": "kis", "query_text": "nguoi dan ong mac ao xanh", "top_k": 5,
    })
    assert code == 200 and d.get("ok") is True
    assert isinstance(d.get("results"), list)
    assert d.get("query_info", {}).get("mode") == "hybrid"
    for r in d["results"]:
        assert "point_id" in r and "payload" in r


def test_search_ocr_only_auto_detected():
    code, d = _post("/api/search", {
        "mode": "text", "task_type": "kis", "ocr_query": "khuyen mai", "top_k": 5,
    })
    assert code == 200 and d.get("ok") is True
    assert d.get("query_info", {}).get("mode") == "ocr"


def test_search_asr_only_auto_detected():
    code, d = _post("/api/search", {
        "mode": "text", "task_type": "kis", "asr_query": "xin chao", "top_k": 5,
    })
    assert code == 200 and d.get("ok") is True
    assert d.get("query_info", {}).get("mode") == "asr"


# ── 3. Traffic filter tích hợp trong KIS (luồng thứ 4 mới) ───────────────────────────────────

def test_traffic_filter_alone_does_not_force_ocr_or_asr_mode():
    # Router có 1 guard riêng: traffic_filter có mặt thì KHÔNG được auto-chuyển sang mode "ocr"/
    # "asr" thuần (2 mode đó không hỗ trợ luồng traffic) - đây là hành vi CỐ Ý cần xác nhận thật.
    code, d = _post("/api/search", {
        "mode": "text", "task_type": "kis", "traffic_filter": {"min_vehicle_count": 1}, "top_k": 5,
    })
    assert code == 200 and d.get("ok") is True
    assert d.get("query_info", {}).get("mode") not in ("ocr", "asr")


def test_traffic_filter_combined_with_text_query_still_hybrid_mode():
    code, d = _post("/api/search", {
        "mode": "text", "task_type": "kis", "query_text": "duong pho dong xe",
        "traffic_filter": {"min_car_count": 2}, "top_k": 5,
    })
    assert code == 200 and d.get("ok") is True
    assert d.get("query_info", {}).get("mode") == "hybrid"


# ── 4. QA ─────────────────────────────────────────────────────────────────────────────────────

def test_qa_answer_returns_candidate_frames():
    code, d = _post("/api/qa/answer", {"question": "co bao nhieu nguoi trong khung hinh", "top_k": 5})
    assert code == 200 and d.get("ok") is True
    assert isinstance(d.get("results"), list)


# ── 5. TRAKE ──────────────────────────────────────────────────────────────────────────────────

def test_trake_align_returns_ok_field():
    code, d = _post("/api/trake/align", {
        "event_descriptions": [
            "nguoi dan ong mo cua", "nguoi dan ong buoc vao phong", "nguoi dan ong ngoi xuong ghe",
        ],
        "top_k_videos": 5,
    })
    assert code == 200
    assert "ok" in d  # trake_align có try/except riêng, luôn trả {"ok": bool, ...} kể cả khi lỗi


def test_trake_span_keyframes(sample_video_id):
    code, d = _get("/api/trake/span-keyframes", video_id=sample_video_id, first_frame=1, last_frame=50, margin=5)
    assert code == 200 and d.get("ok") is True
    assert "span_keyframes" in d


# ── 6. Traffic Analytics (tính năng mới build trong phiên này) ──────────────────────────────

def test_traffic_list_videos():
    code, d = _get("/api/traffic/videos")
    assert code == 200 and d.get("ok") is True
    assert isinstance(d.get("video_ids"), list)


@pytest.fixture(scope="module")
def traffic_video_id():
    _, d = _get("/api/traffic/videos")
    ids = d.get("video_ids") or []
    if not ids:
        pytest.skip(
            "Không có video nào có dữ liệu traffic - chạy scripts/ingest_traffic_detections.py trước "
            "khi chạy các test traffic (xem project doc traffic-detection-segmentation-feature)."
        )
    return ids[0]


def test_traffic_search_without_filter_requires_at_least_one_threshold():
    code, d = _post("/api/traffic/search", {"filters": {}, "top_k": 5})
    assert code == 200
    assert d.get("ok") is False  # đúng hành vi: phải báo lỗi rõ ràng, không trả rỗng âm thầm


def test_traffic_search_results_respect_min_car_count_threshold():
    threshold = 2
    code, d = _post("/api/traffic/search", {"filters": {"min_car_count": threshold}, "top_k": 20})
    assert code == 200 and d.get("ok") is True
    for r in d.get("results", []):
        traffic = (r.get("payload") or {}).get("traffic") or {}
        car_count = traffic.get("det_car_count")
        assert car_count is not None, f"Kết quả thiếu traffic.det_car_count: {r}"
        assert car_count >= threshold, f"Frame {r.get('point_id')} có det_car_count={car_count} < ngưỡng {threshold}"


def test_traffic_stats_time_series_sorted_by_frame_id(traffic_video_id):
    code, d = _get("/api/traffic/stats", video_id=traffic_video_id)
    assert code == 200 and d.get("ok") is True
    stats = d.get("stats", [])
    frame_ids = [s["frame_id"] for s in stats]
    assert frame_ids == sorted(frame_ids), "Time series phải được sắp xếp tăng dần theo frame_id."


def test_traffic_detail_matches_requested_frame(traffic_video_id):
    _, stats_resp = _get("/api/traffic/stats", video_id=traffic_video_id)
    stats = stats_resp.get("stats", [])
    if not stats:
        pytest.skip(f"Video {traffic_video_id} không có time series traffic.")
    frame_id = stats[0]["frame_id"]
    code, d = _get("/api/traffic/detail", video_id=traffic_video_id, frame_id=frame_id)
    assert code == 200 and d.get("ok") is True
    detail = d.get("data") or {}
    assert detail.get("video_id") == traffic_video_id
    assert detail.get("frame_id") == frame_id
    assert "detections" in detail


# ── 7. /api/index (endpoint GHI - chỉ chạy khi opt-in tường minh) ───────────────────────────

@pytest.mark.skipif(not ALLOW_WRITE, reason="Đặt AIC_INTEGRATION_ALLOW_WRITE=1 để bật test ghi dữ liệu này.")
def test_index_frame_write_roundtrip():
    # Dùng idx cực lớn để giảm rủi ro trùng với idx thật đang tồn tại (xem cảnh báo đầu file) -
    # nhưng đây VẪN LÀ THAO TÁC GHI THẬT, không tự dọn dẹp sau test.
    test_idx = 999999999
    code, d = _post("/api/index", {"idx": test_idx, "video_id": "__PYTEST_INTEGRATION__", "frame_id": test_idx})
    assert code == 200
    assert d.get("ok") is True
    assert d.get("idx") == test_idx
