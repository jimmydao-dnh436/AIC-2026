# app/domain/enums/task_type.py
"""
Enums cho các bài toán chính của AIC 2026 và các search mode.
"""
from enum import Enum


class TaskType(str, Enum):
    """3 bài toán chính của cuộc thi AIC."""
    KIS   = "kis"    # Known-Item Search: tìm 1 đoạn video cụ thể
    QA    = "qa"     # Question Answering: trả lời câu hỏi từ nội dung video
    TRAKE = "trake"  # Temporal Known-Item: tìm chuỗi frames theo thời gian


class SearchMode(str, Enum):
    """Các chế độ tìm kiếm tương ứng với các modality."""
    TEXT    = "text"     # Semantic search bằng câu mô tả (CLIP/BEiT3 embedding)
    OCR     = "ocr"      # Tìm văn bản xuất hiện trong frame (BM25 + fuzzy)
    ASR     = "asr"      # Tìm theo lời thoại / transcript âm thanh
    SIMILAR = "similar"  # Tìm frame tương tự theo vector (ANN search)


class RetrievalModel(str, Enum):
    """Embedding model được dùng để encode query."""
    BEIT3 = "beit3"   # BEiT3 — mạnh hơn với multimodal
    CLIP  = "clip"    # CLIP — nhanh hơn, phổ biến hơn
