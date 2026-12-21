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
    keyframe:  Keyframe
    score:     float
    rank:      int            = 0
    raw_payload: dict[str, Any] = field(default_factory=dict)
