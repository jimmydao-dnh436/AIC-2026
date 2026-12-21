# app/domain/entities/keyframe.py
"""
Domain Entity: Keyframe
Đại diện cho 1 điểm dữ liệu trong Qdrant — 1 frame ảnh với đầy đủ metadata.
Không phụ thuộc vào bất kỳ framework hay database cụ thể nào.
"""
from dataclasses import dataclass, field
from typing import Optional

from app.domain.constants import DEFAULT_FPS


@dataclass
class Keyframe:
    """1 frame video = 1 vector + 1 payload metadata trong Qdrant."""
    point_id:      str            # UUID (hash của video_id + frame_id)
    video_id:      str            # VD: "L01_V001"
    frame_id:      int            # Số thứ tự frame trong video

    # ── Metadata (slow path — YOLOv12, OCR, ASR) ──────────────────────────
    objects:       list[str]      = field(default_factory=list)   # ["person", "car"]
    colors:        list[str]      = field(default_factory=list)   # ["red", "blue"]
    ocr_text:      str            = ""     # Văn bản OCR đọc từ frame
    asr_text:      str            = ""     # Transcript lời thoại (Whisper ASR)
    text_description: str         = ""     # Caption tổng hợp mô tả nội dung
    metadata_ready:   bool        = False  # True khi slow path hoàn thành

    # ── Media references ───────────────────────────────────────────────────
    path:          Optional[str]  = None   # Đường dẫn file ảnh keyframe
    video_url:     Optional[str]  = None   # YouTube URL (nếu có)
    frame_stamp:   Optional[float]= None   # Timestamp (giây) trong video
    fps:           int            = DEFAULT_FPS
