# tests/test_qdrant_traffic_store.py — Test QdrantVectorStore.set_payload_batch() và
# structured_filter_search() (tính năng Traffic Analytics) bằng FakeQdrantClient (không cần Qdrant
# server thật). Test THẬT LỚP QdrantVectorStore, không mock lại behaviour bằng tay, để bắt được lỗi
# thật nếu code sau này bị sửa sai.
#
# QdrantVectorStore.__init__ tự gọi self.connect() (thử nối tới Qdrant thật). Trong sandbox này
# không có Qdrant server nên connect() sẽ tự bắt exception và set self.client = None (xem
# qdrant_vector_store.py::connect() - đã đọc kỹ, hành vi graceful-fail này là chủ đích, không phải
# bug) - sau đó test tự gán self.client = FakeQdrantClient() để kiểm tra logic mà không cần server.
import pytest
from qdrant_client.models import Filter

from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore


class _FakePoint:
    def __init__(self, payload):
        self.payload = payload


class FakeQdrantClient:
    """Fake tối giản chỉ implement 2 method mà set_payload_batch/structured_filter_search gọi tới."""

    def __init__(self):
        self.set_payload_calls = []
        self.scroll_calls = []
        self.fail_for_point_ids = set()
        self.scroll_return = []

    def set_payload(self, collection_name, payload, points):
        point_id = points[0]
        if point_id in self.fail_for_point_ids:
            raise RuntimeError(f"simulated Qdrant failure for {point_id}")
        self.set_payload_calls.append({"collection_name": collection_name, "payload": payload, "points": points})

    def scroll(self, collection_name, scroll_filter, with_payload, with_vectors, limit, offset=None):
        self.scroll_calls.append({
            "collection_name": collection_name, "scroll_filter": scroll_filter,
            "with_payload": with_payload, "with_vectors": with_vectors, "limit": limit,
        })
        return self.scroll_return, None


@pytest.fixture
def store():
    s = QdrantVectorStore.__new__(QdrantVectorStore)  # bỏ qua __init__ -> không thử connect() thật
    s.url = "http://localhost:6333"
    s.api_key = None
    s.client = FakeQdrantClient()
    s._memory_vectors = {}
    s._available_vectors = None
    return s


def test_candidate_constraint_is_pushed_into_qdrant_filter(store):
    store.structured_filter_search({"det_car_count": (3, None)}, candidate_indices=[10, 20], k=2)
    conditions = store.client.scroll_calls[-1]["scroll_filter"].must
    assert any(c.key == "idx" and c.match.any == [10, 20] for c in conditions)


def test_asr_join_uses_exact_span_and_video(store):
    store.client.scroll_return = [_FakePoint({"idx": 10, "video_id": "v1", "frame_id": 0})]
    docs = store.keyframes_for_asr_span({"video_id": "v1", "frame_start": 0, "frame_end": 60})
    assert docs[0]["idx"] == 10
    conditions = store.client.scroll_calls[-1]["scroll_filter"].must
    assert any(c.key == "frame_id" and c.range.gte == 0 and c.range.lte == 60 for c in conditions)
    assert any(c.key == "video_id" and c.match.value == "v1" for c in conditions)


# ── set_payload_batch ───────────────────────────────────────────────────────────────────────────

def test_set_payload_batch_calls_set_payload_once_per_point_with_its_own_fields(store):
    updates = {
        "point-a": {"det_car_count": 3, "vehicle_count": 5},
        "point-b": {"det_car_count": 0, "vehicle_count": 1},
    }
    n = store.client.set_payload_calls  # alias for readability
    success = store.set_payload_batch(updates)
    assert success == 2
    assert len(store.client.set_payload_calls) == 2
    by_point = {c["points"][0]: c["payload"] for c in store.client.set_payload_calls}
    assert by_point["point-a"] == {"det_car_count": 3, "vehicle_count": 5}
    assert by_point["point-b"] == {"det_car_count": 0, "vehicle_count": 1}


def test_set_payload_batch_isolates_per_point_failures(store):
    store.client.fail_for_point_ids = {"point-bad"}
    updates = {
        "point-good-1": {"vehicle_count": 1},
        "point-bad": {"vehicle_count": 2},
        "point-good-2": {"vehicle_count": 3},
    }
    success = store.set_payload_batch(updates)
    # 1 điểm lỗi không được làm hỏng 2 điểm còn lại trong batch (yêu cầu trong docstring gốc).
    assert success == 2
    called_points = {c["points"][0] for c in store.client.set_payload_calls}
    assert called_points == {"point-good-1", "point-good-2"}


def test_set_payload_batch_skips_empty_fields_dict(store):
    success = store.set_payload_batch({"point-a": {}, "point-b": {"vehicle_count": 1}})
    assert success == 1


def test_set_payload_batch_returns_zero_when_client_is_none():
    s = QdrantVectorStore.__new__(QdrantVectorStore)
    s.client = None
    assert s.set_payload_batch({"point-a": {"vehicle_count": 1}}) == 0


def test_set_payload_batch_returns_zero_for_empty_updates(store):
    assert store.set_payload_batch({}) == 0


# ── structured_filter_search ────────────────────────────────────────────────────────────────────

def test_structured_filter_search_builds_range_conditions_and_returns_idx_list(store):
    store.client.scroll_return = [_FakePoint({"idx": 501}), _FakePoint({"idx": 502})]
    result = store.structured_filter_search(range_filters={"det_car_count": (3, None)}, k=50)
    assert result == [501, 502]
    assert len(store.client.scroll_calls) == 1
    call = store.client.scroll_calls[0]
    assert call["limit"] == 50
    flt: Filter = call["scroll_filter"]
    assert len(flt.must) == 1  # chỉ 1 điều kiện range, KHÔNG có video_id


def test_structured_filter_search_adds_video_id_condition_when_given(store):
    store.client.scroll_return = []
    store.structured_filter_search(range_filters={"det_car_count": (3, None)}, video_id="N001-V001", k=50)
    flt: Filter = store.client.scroll_calls[0]["scroll_filter"]
    assert len(flt.must) == 2  # range condition + video_id condition


def test_structured_filter_search_builds_two_sided_range(store):
    store.client.scroll_return = []
    store.structured_filter_search(range_filters={"seg_road": (0.2, 0.8)}, k=10)
    flt: Filter = store.client.scroll_calls[0]["scroll_filter"]
    range_cond = flt.must[0].range
    assert range_cond.gte == 0.2
    assert range_cond.lte == 0.8


def test_structured_filter_search_ignores_points_without_int_idx(store):
    store.client.scroll_return = [_FakePoint({"idx": 501}), _FakePoint({"other": "field"}), _FakePoint(None)]
    result = store.structured_filter_search(range_filters={"vehicle_count": (1, None)}, k=10)
    assert result == [501]


def test_structured_filter_search_returns_empty_list_when_no_range_filters(store):
    assert store.structured_filter_search(range_filters={}, k=10) == []


def test_structured_filter_search_returns_empty_list_when_client_is_none():
    s = QdrantVectorStore.__new__(QdrantVectorStore)
    s.client = None
    assert s.structured_filter_search(range_filters={"vehicle_count": (1, None)}, k=10) == []


def test_structured_filter_search_swallows_exceptions_and_returns_empty_list(store):
    def boom(**kwargs):
        raise RuntimeError("qdrant unreachable")
    store.client.scroll = boom
    result = store.structured_filter_search(range_filters={"vehicle_count": (1, None)}, k=10)
    assert result == []
