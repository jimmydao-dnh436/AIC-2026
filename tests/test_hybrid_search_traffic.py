# tests/test_hybrid_search_traffic.py — Test luồng thứ 4 (Traffic) mới thêm vào
# HybridSearchService.search() (cơ chế "conditional boost" hợp nhất Visual/OCR/ASR/Traffic - xem
# docstring trong hybrid_search_service.py). Dùng Fake mongo_repo/qdrant_store/vector_service để
# test đúng LOGIC HỢP NHẤT thật (không mock lại phép tính bằng tay) mà không cần DB/model thật.
#
# Toàn bộ các trường hợp dưới đây được tính tay theo đúng công thức trong search() (k_const=60.0,
# w_vec=1.4, w_ocr=0.8 (task_mode != "qa"), w_asr=0.7, w_traffic=1.3 khi có visual; w_ocr=w_asr=
# w_traffic=1.0 khi KHÔNG có visual) để đảm bảo test không chỉ lặp lại y hệt code mà kiểm chứng độc
# lập bằng số học.
from app.application.services.hybrid_search_service import HybridSearchService


class FakeQdrantStore:
    def __init__(self, traffic_results=None, payload_by_idx=None):
        self._traffic_results = traffic_results or []
        self._payload_by_idx = payload_by_idx or {}
        self.structured_filter_search_calls = []

    def structured_filter_search(self, range_filters, video_id=None, k=100):
        self.structured_filter_search_calls.append(
            {"range_filters": range_filters, "video_id": video_id, "k": k}
        )
        return list(self._traffic_results)

    def get_payload_by_indices(self, indices):
        return [dict(self._payload_by_idx[i], idx=i) for i in indices if i in self._payload_by_idx]


class FakeMongoRepo:
    def __init__(self, ocr_results=None, asr_results=None):
        self._ocr_results = ocr_results or []
        self._asr_results = asr_results or []

    def fuzzy_search(self, detection, objects, operator, text, asr_text, video_id, k):
        if asr_text:
            return list(self._asr_results)
        if text or objects or detection:
            return list(self._ocr_results)
        return []

    def get_by_indices(self, indices):
        return []


class FakeVectorService:
    """vector_service.qdrant_store là nơi HybridSearchService thật sự gọi structured_filter_search
    và get_payload_by_indices (xem search(), bước 4 & 5) - KHÔNG phải qua self.qdrant_store trực
    tiếp, nên Fake này phải có thuộc tính .qdrant_store trỏ tới FakeQdrantStore ở trên."""
    def __init__(self, qdrant_store, visual_results=None):
        self.qdrant_store = qdrant_store
        self._visual_results = visual_results or []  # list[(idx, score)]

    def search(self, query, k, model_name, video_id, augment, language):
        return list(self._visual_results)


def _all_idx_payload(indices):
    return {i: {"video_id": "N001-V001", "frame_id": i} for i in indices}


def test_pure_traffic_only_query_uses_active_sources_shortcut_no_reranking():
    # active_sources == 1 (chỉ traffic) -> search() trả THẲNG topk_traffic, không qua RRF hợp nhất.
    qdrant = FakeQdrantStore(
        traffic_results=[501, 502, 503],
        payload_by_idx=_all_idx_payload([501, 502, 503]),
    )
    service = HybridSearchService(
        mongo_repo=FakeMongoRepo(),
        qdrant_store=None,
        vector_service=FakeVectorService(qdrant_store=qdrant),
    )
    results = service.search(traffic_filter={"det_car_count": 3, "seg_road": 0.4}, k=10)
    assert [r["idx"] for r in results] == [501, 502, 503]
    # Xác nhận traffic_filter được truyền đúng dạng range_filters (min-only, hi=None) vào Qdrant.
    call = qdrant.structured_filter_search_calls[0]
    assert call["range_filters"] == {"det_car_count": (3, None), "seg_road": (0.4, None)}


def test_traffic_filter_with_no_query_and_no_matches_returns_empty():
    qdrant = FakeQdrantStore(traffic_results=[])
    service = HybridSearchService(
        mongo_repo=FakeMongoRepo(), qdrant_store=None,
        vector_service=FakeVectorService(qdrant_store=qdrant),
    )
    assert service.search(traffic_filter={"det_car_count": 999}, k=10) == []


def test_frame_matching_visual_and_traffic_ranks_above_visual_only_frames():
    # topk_visual = [10, 11, 501, 502, 503] (idx 501 ở rank 2); topk_traffic = [501] (chỉ 1 match).
    # Theo công thức (k_const=60, w_vec=1.4, w_traffic=1.3, boost traffic *1.4):
    #   sc(10)  = 1.4/60          = 0.023333
    #   sc(11)  = 1.4/61          = 0.022951
    #   sc(501) = 1.4/62 + (1.3/60)*1.4 = 0.022581 + 0.030333 = 0.052914  <- cao nhất
    #   sc(502) = 1.4/63          = 0.022222
    #   sc(503) = 1.4/64          = 0.021875
    # => Thứ tự kỳ vọng: [501, 10, 11, 502, 503]
    visual = [(10, 0.9), (11, 0.85), (501, 0.8), (502, 0.75), (503, 0.7)]
    qdrant = FakeQdrantStore(
        traffic_results=[501],
        payload_by_idx=_all_idx_payload([10, 11, 501, 502, 503]),
    )
    service = HybridSearchService(
        mongo_repo=FakeMongoRepo(), qdrant_store=None,
        vector_service=FakeVectorService(qdrant_store=qdrant, visual_results=visual),
    )
    results = service.search(query1="xe hoi mau do", traffic_filter={"det_car_count": 3}, k=10)
    assert [r["idx"] for r in results] == [501, 10, 11, 502, 503]


def test_traffic_boosts_but_never_invents_a_frame_not_returned_by_any_stream():
    # idx 999 không nằm trong bất kỳ luồng nào -> không được xuất hiện trong kết quả dù có điểm cao.
    visual = [(10, 0.9)]
    qdrant = FakeQdrantStore(traffic_results=[501], payload_by_idx=_all_idx_payload([10, 501]))
    service = HybridSearchService(
        mongo_repo=FakeMongoRepo(), qdrant_store=None,
        vector_service=FakeVectorService(qdrant_store=qdrant, visual_results=visual),
    )
    results = service.search(query1="q", traffic_filter={"det_car_count": 3}, k=10)
    returned = {r["idx"] for r in results}
    assert 999 not in returned
    assert returned == {10, 501}


def test_ocr_plus_traffic_without_visual_still_ranks_and_merges():
    # KHÔNG có query hình ảnh -> nhánh has_visual=False, w_ocr=w_asr=w_traffic=1.0 (k_const=60).
    #   sc(500) = 1/60          = 0.016667
    #   sc(501) = 1/61 + 1/60   = 0.016393 + 0.016667 = 0.033060   <- khớp CẢ ocr lẫn traffic, cao nhất
    #   sc(502) = 1/61          = 0.016393
    # => Thứ tự kỳ vọng: [501, 500, 502]
    qdrant = FakeQdrantStore(traffic_results=[501, 502], payload_by_idx=_all_idx_payload([500, 501, 502]))
    service = HybridSearchService(
        mongo_repo=FakeMongoRepo(ocr_results=[500, 501]), qdrant_store=None,
        vector_service=FakeVectorService(qdrant_store=qdrant),
    )
    results = service.search(text="bien so xe", traffic_filter={"det_car_count": 1}, k=10)
    assert [r["idx"] for r in results] == [501, 500, 502]


def test_no_traffic_filter_means_traffic_stream_is_not_invoked():
    qdrant = FakeQdrantStore(traffic_results=[501, 502], payload_by_idx=_all_idx_payload([10]))
    visual = [(10, 0.9)]
    service = HybridSearchService(
        mongo_repo=FakeMongoRepo(), qdrant_store=None,
        vector_service=FakeVectorService(qdrant_store=qdrant, visual_results=visual),
    )
    results = service.search(query1="q", k=10)  # traffic_filter mặc định None
    assert qdrant.structured_filter_search_calls == []  # KHÔNG gọi Qdrant traffic khi không lọc
    assert [r["idx"] for r in results] == [10]
