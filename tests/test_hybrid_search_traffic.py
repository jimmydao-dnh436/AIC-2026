"""Regression tests: traffic is a hard candidate constraint (paper Eq. 7)."""
from app.application.services.hybrid_search_service import HybridSearchService


class FakeQdrantStore:
    def __init__(self, traffic_results=None, payload_by_idx=None):
        self._traffic_results = traffic_results or []
        self._payload_by_idx = payload_by_idx or {}
        self.structured_filter_search_calls = []

    def structured_filter_search(self, range_filters, video_id=None, k=100, candidate_indices=None):
        self.structured_filter_search_calls.append(
            {"range_filters": range_filters, "video_id": video_id, "k": k}
        )
        return [i for i in self._traffic_results if candidate_indices is None or i in candidate_indices][:k]

    def get_payload_by_indices(self, indices):
        return [dict(self._payload_by_idx[i], idx=i) for i in indices if i in self._payload_by_idx]


class FakeMongoRepo:
    def __init__(self, ocr_results=None, asr_results=None):
        self._ocr_results = ocr_results or []
        self._asr_results = asr_results or []

    def search_ocr(self, query, limit=100, video_id=None):
        return [{"idx": i, "lexical_score": 1.0} for i in self._ocr_results][:limit]

    def search_asr(self, query, limit=100, video_id=None, keyframe_provider=None):
        return [{"idx": i, "lexical_score": 1.0} for i in self._asr_results][:limit]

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
    call = qdrant.structured_filter_search_calls[0]
    assert call["range_filters"] == {"det_car_count": (3, None), "seg_road": (0.4, None)}


def test_traffic_filter_with_no_query_and_no_matches_returns_empty():
    qdrant = FakeQdrantStore(traffic_results=[])
    service = HybridSearchService(
        mongo_repo=FakeMongoRepo(), qdrant_store=None,
        vector_service=FakeVectorService(qdrant_store=qdrant),
    )
    assert service.search(traffic_filter={"det_car_count": 999}, k=10) == []


def test_traffic_constraint_removes_visual_frames_below_threshold():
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
    assert [r["idx"] for r in results] == [501]


def test_traffic_does_not_add_unretrieved_frames():
    visual = [(10, 0.9)]
    qdrant = FakeQdrantStore(traffic_results=[501], payload_by_idx=_all_idx_payload([10, 501]))
    service = HybridSearchService(
        mongo_repo=FakeMongoRepo(), qdrant_store=None,
        vector_service=FakeVectorService(qdrant_store=qdrant, visual_results=visual),
    )
    results = service.search(query1="q", traffic_filter={"det_car_count": 3}, k=10)
    returned = {r["idx"] for r in results}
    assert 999 not in returned
    assert returned == set()


def test_traffic_filters_lexical_only_results():
    qdrant = FakeQdrantStore(traffic_results=[501, 502], payload_by_idx=_all_idx_payload([500, 501, 502]))
    service = HybridSearchService(
        mongo_repo=FakeMongoRepo(ocr_results=[500, 501]), qdrant_store=None,
        vector_service=FakeVectorService(qdrant_store=qdrant),
    )
    results = service.search(text="bien so xe", traffic_filter={"det_car_count": 1}, k=10)
    assert [r["idx"] for r in results] == [501]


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
