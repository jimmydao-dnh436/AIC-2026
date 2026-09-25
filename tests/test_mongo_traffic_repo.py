# tests/test_mongo_traffic_repo.py — Test 3 method traffic mới trên MongoMetadataRepository
# (get_traffic_detail, get_traffic_stats, list_traffic_video_ids) bằng Fake collection (không cần
# MongoDB thật). Bỏ qua __init__ thật (nó tự gọi connect() và thử ping MongoDB thật, mất tới ~10s
# timeout khi không có server - xem mongo_repository.py::connect()) bằng __new__ + gán thẳng
# traffic_collection = FakeCollection().
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository


class FakeCursor:
    def __init__(self, docs):
        self._docs = list(docs)
        self._sort_key = None

    def sort(self, key, direction):
        reverse = direction < 0
        self._docs = sorted(self._docs, key=lambda d: d.get(key), reverse=reverse)
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeTrafficCollection:
    def __init__(self, docs):
        self.docs = docs  # list[dict], mỗi dict có video_id/frame_id/...
        self.find_one_calls = []
        self.find_calls = []
        self.distinct_calls = []
        self.raise_on = None  # tên method để giả lập lỗi, vd "find_one"

    def find_one(self, query, projection=None):
        self.find_one_calls.append(query)
        if self.raise_on == "find_one":
            raise RuntimeError("simulated mongo failure")
        for d in self.docs:
            if d.get("video_id") == query.get("video_id") and d.get("frame_id") == query.get("frame_id"):
                return {k: v for k, v in d.items() if k != "_id"}
        return None

    def find(self, query, projection=None):
        self.find_calls.append(query)
        if self.raise_on == "find":
            raise RuntimeError("simulated mongo failure")
        matched = [d for d in self.docs if d.get("video_id") == query.get("video_id")]
        if projection:
            keep = {k for k, v in projection.items() if v == 1}
            matched = [{k: v for k, v in d.items() if k in keep} for d in matched]
        return FakeCursor(matched)

    def distinct(self, field):
        self.distinct_calls.append(field)
        if self.raise_on == "distinct":
            raise RuntimeError("simulated mongo failure")
        # pymongo's real distinct() trả về 1 list KHÔNG sắp xếp, có thể lẫn None/"" - việc lọc và
        # sort là trách nhiệm của list_traffic_video_ids() thật, không phải của fake này. Sort ở
        # đây (trước khi lọc) sẽ ném TypeError khi so sánh None với str, che giấu bug thật nếu có.
        seen = []
        for d in self.docs:
            v = d.get(field)
            if v not in seen:
                seen.append(v)
        return seen


def _make_repo(traffic_collection):
    repo = MongoMetadataRepository.__new__(MongoMetadataRepository)  # bỏ qua __init__ (kết nối thật)
    repo.traffic_collection = traffic_collection
    return repo


SAMPLE_DOCS = [
    {"video_id": "N001-V001", "frame_id": 100, "timestamp_s": 4.0, "vehicle_count": 3,
     "seg_road": 0.5, "traffic_density_proxy": 0.3, "detections": [{"class": "car"}]},
    {"video_id": "N001-V001", "frame_id": 50, "timestamp_s": 2.0, "vehicle_count": 1,
     "seg_road": 0.6, "traffic_density_proxy": 0.1, "detections": []},
    {"video_id": "N002-V001", "frame_id": 10, "timestamp_s": 1.0, "vehicle_count": 5,
     "seg_road": 0.4, "traffic_density_proxy": 0.5, "detections": []},
]


# ── get_traffic_detail ──────────────────────────────────────────────────────────────────────────

def test_get_traffic_detail_returns_matching_doc():
    repo = _make_repo(FakeTrafficCollection(SAMPLE_DOCS))
    doc = repo.get_traffic_detail("N001-V001", 100)
    assert doc is not None
    assert doc["vehicle_count"] == 3
    assert doc["detections"] == [{"class": "car"}]


def test_get_traffic_detail_returns_none_when_no_match():
    repo = _make_repo(FakeTrafficCollection(SAMPLE_DOCS))
    assert repo.get_traffic_detail("N999-V999", 1) is None


def test_get_traffic_detail_returns_none_when_collection_is_none():
    repo = _make_repo(None)
    assert repo.get_traffic_detail("N001-V001", 100) is None


def test_get_traffic_detail_swallows_exceptions():
    coll = FakeTrafficCollection(SAMPLE_DOCS)
    coll.raise_on = "find_one"
    repo = _make_repo(coll)
    assert repo.get_traffic_detail("N001-V001", 100) is None


def test_get_traffic_detail_casts_ids_to_str_and_int():
    # Router truyền video_id có thể là str, frame_id thường là str từ query param -> phải ép kiểu
    # int trước khi so khớp (đúng như get_traffic_detail() thật làm: int(frame_id)).
    repo = _make_repo(FakeTrafficCollection(SAMPLE_DOCS))
    doc = repo.get_traffic_detail("N001-V001", "100")
    assert doc is not None and doc["vehicle_count"] == 3


# ── get_traffic_stats ───────────────────────────────────────────────────────────────────────────

def test_get_traffic_stats_returns_sorted_by_frame_id_ascending():
    repo = _make_repo(FakeTrafficCollection(SAMPLE_DOCS))
    stats = repo.get_traffic_stats("N001-V001")
    assert [s["frame_id"] for s in stats] == [50, 100]


def test_get_traffic_stats_only_includes_requested_video():
    repo = _make_repo(FakeTrafficCollection(SAMPLE_DOCS))
    stats = repo.get_traffic_stats("N002-V001")
    assert len(stats) == 1 and stats[0]["frame_id"] == 10


def test_get_traffic_stats_returns_empty_list_when_collection_is_none():
    repo = _make_repo(None)
    assert repo.get_traffic_stats("N001-V001") == []


def test_get_traffic_stats_returns_empty_list_when_video_id_falsy():
    repo = _make_repo(FakeTrafficCollection(SAMPLE_DOCS))
    assert repo.get_traffic_stats("") == []


def test_get_traffic_stats_swallows_exceptions():
    coll = FakeTrafficCollection(SAMPLE_DOCS)
    coll.raise_on = "find"
    repo = _make_repo(coll)
    assert repo.get_traffic_stats("N001-V001") == []


# ── list_traffic_video_ids ──────────────────────────────────────────────────────────────────────

def test_list_traffic_video_ids_returns_sorted_distinct_ids():
    repo = _make_repo(FakeTrafficCollection(SAMPLE_DOCS))
    assert repo.list_traffic_video_ids() == ["N001-V001", "N002-V001"]


def test_list_traffic_video_ids_filters_out_falsy_values():
    docs = SAMPLE_DOCS + [{"video_id": None, "frame_id": 1}, {"video_id": "", "frame_id": 2}]
    repo = _make_repo(FakeTrafficCollection(docs))
    ids = repo.list_traffic_video_ids()
    assert None not in ids and "" not in ids
    assert ids == ["N001-V001", "N002-V001"]


def test_list_traffic_video_ids_returns_empty_list_when_collection_is_none():
    repo = _make_repo(None)
    assert repo.list_traffic_video_ids() == []


def test_list_traffic_video_ids_swallows_exceptions():
    coll = FakeTrafficCollection(SAMPLE_DOCS)
    coll.raise_on = "distinct"
    repo = _make_repo(coll)
    assert repo.list_traffic_video_ids() == []
