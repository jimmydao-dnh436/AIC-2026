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


def test_hybrid_search_exclude_indices() -> None:
    from app.application.services.hybrid_search_service import HybridSearchService

    mock_mongo = MagicMock()
    mock_vector = MagicMock()
    # Giả sử vector search trả về 5 keyframes: 101, 102, 103, 104, 105
    mock_vector.search.return_value = [
        (101, 0.95),
        (102, 0.90),
        (103, 0.85),
        (104, 0.80),
        (105, 0.75),
    ]
    # mock get_payload_by_indices
    mock_vector.qdrant_store.get_payload_by_indices.side_effect = lambda ids: [
        {"idx": i, "video_id": "L21_V001", "frame_id": i} for i in ids
    ]

    svc = HybridSearchService(
        mongo_repo=mock_mongo,
        qdrant_store=mock_vector.qdrant_store,
        vector_service=mock_vector,
    )

    # Loại bỏ 101 và 103 khỏi kết quả tìm kiếm
    exclude = {101, 103}
    results = svc.search(query1="test query", k=3, exclude_indices=exclude)

    result_indices = [r["idx"] for r in results]
    assert 101 not in result_indices
    assert 103 not in result_indices
    assert result_indices == [102, 104, 105]
    assert len(results) == 3


def test_qa_service_exclude_indices() -> None:
    from app.application.services.qa_answering_service import QAAnsweringService

    mock_mongo = MagicMock()
    mock_qdrant = MagicMock()
    mock_ocr = MagicMock()
    mock_asr = MagicMock()
    mock_hybrid = MagicMock()

    mock_hybrid.search.return_value = [
        {"idx": 201, "video_id": "L21_V001", "frame_id": 10, "text_description": "frame 10"},
        {"idx": 202, "video_id": "L21_V001", "frame_id": 20, "text_description": "frame 20"},
    ]

    qa_svc = QAAnsweringService(
        mongo_repo=mock_mongo,
        qdrant_store=mock_qdrant,
        ocr_service=mock_ocr,
        asr_service=mock_asr,
        hybrid_service=mock_hybrid,
    )

    qa_svc.answer_question(
        question="ai đang lái xe?",
        top_k=5,
        exclude_indices={200, 203},
    )

    # Kiểm tra hybrid_service.search được gọi kèm param exclude_indices
    mock_hybrid.search.assert_called_once()
    _, kwargs = mock_hybrid.search.call_args
    assert kwargs.get("exclude_indices") == {200, 203}

