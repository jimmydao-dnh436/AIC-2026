"""Unit test cho Keyframe entity và SearchResult."""
from app.domain.entities.keyframe import Keyframe
from app.domain.entities.search_result import SearchResult


def test_keyframe_creation() -> None:
    kf = Keyframe(
        point_id="12345",
        video_id="L21_V001",
        frame_id=1500,
        objects=["person", "car"],
        ocr_text="HOP BAO",
        text_description="Mô tả sự kiện",
    )
    assert kf.point_id == "12345"
    assert kf.video_id == "L21_V001"
    assert kf.frame_id == 1500
    assert "person" in kf.objects


def test_search_result_creation() -> None:
    kf = Keyframe(
        point_id="12345",
        video_id="L21_V001",
        frame_id=1500,
    )
    sr = SearchResult(
        keyframe=kf,
        score=0.95,
        rank=1,
    )
    assert sr.score == 0.95
    assert sr.keyframe.video_id == "L21_V001"
