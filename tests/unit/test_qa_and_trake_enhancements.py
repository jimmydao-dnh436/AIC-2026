from unittest.mock import MagicMock
import numpy as np

from app.application.services.qa_answering_service import QAAnsweringService
from app.application.services.trake_alignment_service import TRAKEAlignmentService


def test_qa_evidence_frame_retrieval_pure_vector():
    mock_mongo = MagicMock()
    mock_qdrant = MagicMock()
    mock_qdrant.get_payload_by_indices.return_value = [
        {"idx": 101, "video_id": "L21_V001", "frame_id": 500, "fps": 25, "frame_stamp": 20.0}
    ]
    mock_ocr = MagicMock()
    mock_asr = MagicMock()
    mock_hybrid = MagicMock()
    mock_hybrid.last_resolution = {"visual_context": "con mèo màu vàng", "historical_entities": []}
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
    assert result["cross_temporal_resolution"] == mock_hybrid.last_resolution
    assert result["question"] == "Đoạn clip có con mèo màu vàng"
    assert len(result["candidate_frames"]) == 1
    assert result["candidate_frames"][0]["video_id"] == "L21_V001"
    assert result["candidate_frames"][0]["frame_id"] == 500
    assert result["candidate_frames"][0]["submission_code"] == 'L21_V001, 500, ""'
    mock_hybrid.search.assert_called_once()


def test_trake_event_span_keyframes_margin(monkeypatch):
    # Span selection uses stored timestamps and must not load a real embedding model.
    mock_query_encoding = MagicMock()  # port stub: get_encoder returns a mock, no model is loaded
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
        query_encoding=mock_query_encoding,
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


def test_qa_question_cleaning_and_jina_defaults():
    # Kiểm tra hàm làm sạch câu hỏi nghi vấn thành câu mô tả thị giác
    q1 = "Người dẫn chương trình nam tên là gì?"
    cleaned1 = QAAnsweringService._clean_question_for_visual(q1)
    assert "tên là gì" not in cleaned1.lower()
    assert "người dẫn chương trình nam" in cleaned1.lower()

    q2 = "Cho biết chiếc xe ô tô màu đỏ ở đâu?"
    cleaned2 = QAAnsweringService._clean_question_for_visual(q2)
    assert "cho biết" not in cleaned2.lower()
    assert "ở đâu" not in cleaned2.lower()
    assert "chiếc xe ô tô" in cleaned2.lower()

    mock_mongo = MagicMock()
    mock_qdrant = MagicMock()
    mock_qdrant.get_payload_by_indices.return_value = []
    mock_ocr = MagicMock()
    mock_asr = MagicMock()
    mock_hybrid = MagicMock()
    mock_hybrid.search.return_value = []

    qa_svc = QAAnsweringService(
        mongo_repo=mock_mongo,
        qdrant_store=mock_qdrant,
        ocr_service=mock_ocr,
        asr_service=mock_asr,
        hybrid_service=mock_hybrid,
    )

    qa_svc.answer_question(
        question="Ai là người phát biểu đầu tiên trong buổi lễ?",
        ocr_query="HỘI NGHỊ",
        asr_query="chào mừng",
    )

    # Đảm bảo gọi hybrid_service với task_mode='qa', model_name='jina'
    mock_hybrid.search.assert_called_once()
    kwargs = mock_hybrid.search.call_args.kwargs
    assert kwargs.get("task_mode") == "qa"
    assert kwargs.get("model_name") == "jina"
    assert kwargs.get("text") == "HỘI NGHỊ"
    assert kwargs.get("asr_text") == "chào mừng"


def test_qa_asr_segment_deduplication_single_first_frame():
    """
    Kiểm tra: Nếu search ra nhiều frame topk nhưng cùng thuộc 1 đoạn ASR,
    thì chỉ giữ lại duy nhất 1 frame đầu tiên (frame_id sớm nhất) của đoạn ASR đó.
    """
    mock_mongo = MagicMock()

    # Giả lập 1 phân đoạn ASR duy nhất kéo dài từ 4.0s đến 15.0s (frame 100 -> 375)
    # The service now reads ASR segments through the metadata port, not the raw collection.
    mock_mongo.asr_segments_for_video_ranges.return_value = [
        {
            "_id": "seg_001",
            "video_id": "L01_V001",
            "t_start": 4.0,
            "t_end": 15.0,
            "frame_start": 100,
            "frame_end": 375,
            "text": "Chào mừng quý vị đến với chương trình thời sự hôm nay"
        }
    ]

    # Giả lập 10 frames trả về từ hybrid search, trong đó 5 frame thuộc phân đoạn ASR trên
    # Các frame trong đoạn ASR: frame 100, 150, 200, 250, 300
    # Và 2 frames độc lập khác
    simulated_candidates = [
        {"idx": 1, "video_id": "L01_V001", "frame_id": 200, "fps": 25, "frame_stamp": 8.0, "score": 0.95},
        {"idx": 2, "video_id": "L01_V001", "frame_id": 100, "fps": 25, "frame_stamp": 4.0, "score": 0.94},
        {"idx": 3, "video_id": "L01_V001", "frame_id": 250, "fps": 25, "frame_stamp": 10.0, "score": 0.93},
        {"idx": 4, "video_id": "L01_V001", "frame_id": 150, "fps": 25, "frame_stamp": 6.0, "score": 0.92},
        {"idx": 5, "video_id": "L01_V001", "frame_id": 300, "fps": 25, "frame_stamp": 12.0, "score": 0.91},
        {"idx": 6, "video_id": "L02_V005", "frame_id": 800, "fps": 25, "frame_stamp": 32.0, "score": 0.85},
        {"idx": 7, "video_id": "L03_V009", "frame_id": 1200, "fps": 25, "frame_stamp": 48.0, "score": 0.80},
    ]

    mock_qdrant = MagicMock()
    mock_qdrant.get_payload_by_indices.return_value = simulated_candidates
    mock_ocr = MagicMock()
    mock_asr = MagicMock()
    mock_hybrid = MagicMock()
    mock_hybrid.search.return_value = simulated_candidates

    qa_svc = QAAnsweringService(
        mongo_repo=mock_mongo,
        qdrant_store=mock_qdrant,
        ocr_service=mock_ocr,
        asr_service=mock_asr,
        hybrid_service=mock_hybrid,
    )

    result = qa_svc.answer_question(
        question="Thời sự hôm nay",
        top_k=10,
    )

    assert result["ok"] is True
    candidate_frames = result["candidate_frames"]

    # Trong 5 frame của L01_V001 thuộc cùng segment seg_001,
    # chỉ có duy nhất 1 frame đầu tiên (frame_id=100) được giữ lại!
    l01_frames = [f for f in candidate_frames if f["video_id"] == "L01_V001"]
    assert len(l01_frames) == 1
    assert l01_frames[0]["frame_id"] == 100
    assert "chương trình thời sự" in l01_frames[0]["asr_text"]

    # Tổng số frame sau deduplicate phải là 1 (từ L01) + 2 (từ L02, L03) = 3 frames
    assert len(candidate_frames) == 3
    assert [f["video_id"] for f in candidate_frames] == ["L01_V001", "L02_V005", "L03_V009"]


def test_dante_dp_align_monotonicity_and_recurrence():
    from app.application.services.trake_alignment_service import dp_align

    # 3 events, 5 frames
    sim = np.array([
        [0.9, 0.2, 0.1, 0.1, 0.1],
        [0.1, 0.8, 0.3, 0.2, 0.1],
        [0.1, 0.1, 0.2, 0.9, 0.1],
    ], dtype=np.float32)

    score, path = dp_align(sim)
    assert len(path) == 3
    assert path[0] < path[1] < path[2]
    assert path == [0, 1, 3]
    assert score > 0


def test_dante_dp_align_with_timestamps_and_gap():
    from app.application.services.trake_alignment_service import dp_align

    sim = np.array([
        [0.8, 0.1, 0.1],
        [0.1, 0.8, 0.9],
    ], dtype=np.float32)

    # Frame 0 at 0s, Frame 1 at 100s, Frame 2 at 400s
    # Max adjacent gap = 240s -> gap between 0 and 1 is 100s (<= 240s, valid)
    # Gap between 0 and 2 is 400s (> 240s, invalid for jump directly from 0 to 2)
    timestamps = [0.0, 100.0, 400.0]
    score, path = dp_align(sim, timestamps=timestamps, max_adjacent_gap=240.0)
    assert path == [0, 1]


def test_dante_dp_align_empty_or_insufficient_frames():
    from app.application.services.trake_alignment_service import dp_align

    sim_empty = np.zeros((3, 2), dtype=np.float32)
    score, path = dp_align(sim_empty)
    assert score <= -1e8
    assert path == []


