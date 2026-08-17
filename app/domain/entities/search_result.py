# app/domain/entities/search_result.py
"""
Domain Entity: SearchResult
Kết quả trả về sau khi tìm kiếm — bao gồm thông tin về frame và điểm tương đồng.
"""
from dataclasses import dataclass, field
from typing import Any
from .keyframe import Keyframe


@dataclass
class SearchResult:
    """1 kết quả tìm kiếm: frame + score + raw payload từ database."""
    keyframe:  Keyframe
    score:     float          # Điểm tương đồng cosine [0.0, 1.0]
    rank:      int            = 0
    raw_payload: dict[str, Any] = field(default_factory=dict)  # Raw JSON từ Qdrant
