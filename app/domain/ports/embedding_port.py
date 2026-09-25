# app/domain/ports/embedding_port.py
"""
Port (Abstract Interface) — Embedding Encoder
Định nghĩa contract để encode text/image thành vector.
Infrastructure sẽ implement bằng CLIP hoặc BEiT3.
"""
from abc import ABC, abstractmethod
import numpy as np


class EmbeddingPort(ABC):
    """Abstract Interface định nghĩa contract mã hóa văn bản thành vector embedding."""

    @abstractmethod
    def encode_text(self, queries: list[str]) -> np.ndarray:
        """Encode danh sách câu truy vấn thành mảng vector đặc trưng [N, D] chuẩn hóa L2."""
        ...
