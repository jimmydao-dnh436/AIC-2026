"""Unit test cho Application Services (Reranking, Temporal, QA, TRAKE, OCR, ASR)."""
from unittest.mock import MagicMock
from app.application.services.hybrid_search_service import _rrf_ranking_temporal
from app.application.services.reranking_service import RerankingService
from app.application.services.ocr_search_service import OCRSearchService
from app.application.services.asr_search_service import ASRSearchService
from app.application.services.similar_search_service import SimilarSearchService
from app.domain.enums.task_type import TaskType


def test_rrf_ranking_temporal() -> None:
    topk1 = [10, 20, 30]
    topk2 = [11, 21, 31]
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


def test_ocr_search_service() -> None:
    mock_mongo = MagicMock()
    mock_mongo.search_ocr.return_value = [
        {"idx": 1001, "video_id": "L21_V001", "frame_id": 50, "ocr_text": "HOP BAO"},
        {"idx": 1002, "video_id": "L21_V001", "frame_id": 60, "ocr_text": "HOP BAO 2"},
    ]
    svc = OCRSearchService(mongo_repo=mock_mongo)
    results = svc.search(ocr_query="HOP BAO", k=10)
    assert len(results) == 2
    assert results[0]["idx"] == 1001
    mock_mongo.search_ocr.assert_called_once_with(query="HOP BAO", limit=10, video_id=None)


def test_asr_search_service() -> None:
    mock_mongo = MagicMock()
    mock_mongo.search_asr.return_value = [
        {"idx": 2001, "video_id": "L22_V001", "frame_id": 300, "asr_text": "nong nghiep"}
    ]
    svc = ASRSearchService(mongo_repo=mock_mongo)
    results = svc.search(asr_query="nong nghiep", k=10)
    assert len(results) == 1
    assert results[0]["idx"] == 2001
    mock_mongo.search_asr.assert_called_once_with(query="nong nghiep", limit=10, video_id=None)


def test_similar_search_service() -> None:
    mock_qdrant = MagicMock()
    mock_qdrant.get_vector_by_idx.return_value = [0.1] * 1024
    mock_qdrant.vector_search.return_value = [(3001, 0.98), (3002, 0.95)]
    mock_mongo = MagicMock()
    mock_mongo.get_by_indices.return_value = [
        {"idx": 3001, "video_id": "L23_V001", "frame_id": 10},
        {"idx": 3002, "video_id": "L23_V001", "frame_id": 12},
    ]
    svc = SimilarSearchService(qdrant_store=mock_qdrant, mongo_repo=mock_mongo)
    res = svc.search(point_id="3000", k=5)
    assert len(res) == 2
