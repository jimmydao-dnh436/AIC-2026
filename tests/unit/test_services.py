"""Unit test cho Application Services."""
from app.application.services.hybrid_search_service import _rrf_ranking_temporal
from app.application.services.reranking_service import RerankingService
from app.domain.enums.task_type import TaskType


def test_rrf_ranking_temporal() -> None:
    topk1 = [10, 20, 30]
    topk2 = [11, 21, 31]  # adjacent offset
    topk3 = [12, 22, 32]
    ranked = _rrf_ranking_temporal(topk1, topk2, topk3, wd=5)
    assert len(ranked) == 3
    assert 10 in ranked


def test_reranking_service_kis() -> None:
    svc = RerankingService()
    docs = [
        {"idx": 1, "video_id": "L21_V001", "frame_id": 100, "score": 0.8},
        {"idx": 2, "video_id": "L21_V001", "frame_id": 105, "score": 0.82},
        {"idx": 3, "video_id": "L21_V002", "frame_id": 200, "score": 0.9},
    ]
    reranked = svc.rerank_docs(docs, task_type=TaskType.KIS)
    assert len(reranked) == 3
