import pytest
from unittest.mock import MagicMock
import numpy as np

from app.application.services.qa_answering_service import QAAnsweringService
from app.application.services.trake_alignment_service import TRAKEAlignmentService


def test_qa_evidence_frame_retrieval_pure_vector():
    mock_mongo = MagicMock()
    mock_mongo.db = None
    mock_qdrant = MagicMock()
    mock_qdrant.get_payload_by_indices.return_value = [
        {"idx": 101, "video_id": "L21_V001", "frame_id": 500, "fps": 25, "frame_stamp": 20.0}
    ]
    mock_ocr = MagicMock()
    mock_asr = MagicMock()
    mock_hybrid = MagicMock()
    mock_hybrid.search.return_value = [
        {"idx": 101, "video_id": "L21_V001", "frame_id": 500, "score": 0.95}
    ]

    qa_service = QAAnsweringService(
        mongo_repo=mock_mongo,
        qdrant_store=mock_qdrant,
        ocr_service=mock_ocr,
        asr_service=mock_asr,
        hybrid_service=mock_hybrid,
    )

    result = qa_service.answer_question(
        question="Đoạn clip có con mèo màu vàng",
        video_id_filter="L21_V001",
        top_k=10,
    )

    assert result["ok"] is True
    assert result["question"] == "Đoạn clip có con mèo màu vàng"
    assert len(result["candidate_frames"]) == 1
    assert result["candidate_frames"][0]["video_id"] == "L21_V001"
    assert result["candidate_frames"][0]["frame_id"] == 500
    assert result["candidate_frames"][0]["submission_code"] == 'L21_V001, 500, ""'
    mock_hybrid.search.assert_called_once()


def test_trake_event_span_keyframes_margin():
    mock_qdrant = MagicMock()
    mock_mongo = MagicMock()

    # Giả lập 40 keyframes trong 1 video (order 0 -> 39, frame_ids 1000 -> 1039)
    frame_ids_all = [1000 + i for i in range(40)]
    orders_all = list(range(40))
    payloads_all = [
        {"frame_stamp": float(i * 2), "path": f"path_{i}", "fps": 25.0} for i in range(40)
    ]
    mock_qdrant.video_matrix.return_value = (frame_ids_all, orders_all, payloads_all, np.zeros((40, 1280)))

    trake_service = TRAKEAlignmentService(
        qdrant_store=mock_qdrant,
        mongo_repo=mock_mongo,
    )

    # E1 ở frame 1010 (index 10), E2 ở frame 1020 (index 20)
    # Margin = 5 -> Start index = max(0, 10 - 5) = 5 (frame 1005)
    # End index = min(39, 20 + 5) = 25 (frame 1025) -> Total = 21 keyframes
    span_frames = trake_service.get_event_span_keyframes(
        video_id="L21_V001",
        f_first=1010,
        f_last=1020,
        margin=5,
    )

    assert len(span_frames) == 21
    assert span_frames[0]["frame_id"] == 1005
    assert span_frames[-1]["frame_id"] == 1025
    # Kiểm tra anchor flags
    assert span_frames[5]["is_event_anchor"] is True   # frame 1010
    assert span_frames[15]["is_event_anchor"] is True  # frame 1020
    assert span_frames[0]["is_event_anchor"] is False  # frame 1005
