# app/application/dto.py
"""
Data Transfer Objects (DTO) — tầng Application.
Các Pydantic model dùng làm request/response contract cho API layer.
Tách biệt khỏi Domain Entities.
"""
from pydantic import BaseModel, Field
from typing import Optional, Any
from app.domain.enums.task_type import TaskType, SearchMode, RetrievalModel


class TextSearchRequest(BaseModel):
    """Request cho Text Retrieval — tìm kiếm bằng câu mô tả ngữ nghĩa."""
    query_text:       str            = Field(..., description="Câu mô tả nội dung cảnh video")
    top_k:            int            = Field(100, ge=1, le=500)
    video_id_filter:  Optional[str]  = Field(None, description="Giới hạn trong 1 video")
    task_type:        TaskType       = TaskType.KIS
    model:            RetrievalModel = RetrievalModel.BEIT3


class OCRSearchRequest(BaseModel):
    """Request cho OCR Search — tìm theo văn bản xuất hiện trong frame."""
    ocr_query:        str            = Field(..., description="Văn bản cần tìm trong hình ảnh")
    top_k:            int            = Field(100, ge=1, le=500)
    video_id_filter:  Optional[str]  = None
    task_type:        TaskType       = TaskType.KIS
    fuzzy:            bool           = Field(True, description="Bật fuzzy matching để xử lý lỗi OCR")


class ASRSearchRequest(BaseModel):
    """Request cho ASR Search — tìm theo lời thoại / transcript âm thanh."""
    asr_query:        str            = Field(..., description="Nội dung âm thanh / lời thoại cần tìm")
    top_k:            int            = Field(100, ge=1, le=500)
    video_id_filter:  Optional[str]  = None
    task_type:        TaskType       = TaskType.KIS
    semantic:         bool           = Field(True, description="Dùng embedding để semantic search thay vì keyword")


class SimilarSearchRequest(BaseModel):
    """Request cho Similar Frame Search — tìm frame tương tự theo vector."""
    similar_to_point_id: str        = Field(..., description="UUID của frame tham chiếu")
    top_k:            int            = Field(50, ge=1, le=500)
    video_id_filter:  Optional[str]  = None
    task_type:        TaskType       = TaskType.KIS


# ── Response DTOs ─────────────────────────────────────────────────────────────

class KeyframeResponse(BaseModel):
    """Kết quả 1 keyframe — bao gồm đầy đủ metadata từ database."""
    point_id:     str
    score:        float
    rank:         int
    video_id:     str
    frame_id:     int
    objects:      list[str]
    colors:       list[str]
    ocr_text:     str
    asr_text:     str
    text_description: str
    frame_stamp:  Optional[float]
    fps:          int
    path:         Optional[str]
    video_url:    Optional[str]
    payload:      dict[str, Any]    # Raw JSON payload từ Qdrant — dùng cho JSON export


class SearchResponse(BaseModel):
    """Response cho toàn bộ search request."""
    results:      list[KeyframeResponse]
    total:        int
    query_info:   dict[str, Any]    # Thông tin về query đã thực hiện (mode, params...)
