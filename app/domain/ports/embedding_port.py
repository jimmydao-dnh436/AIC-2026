# app/domain/ports/embedding_port.py
"""
Port (Abstract Interface) — Embedding Encoder
Định nghĩa contract để encode text/image thành vector.
Infrastructure sẽ implement bằng CLIP hoặc BEiT3.
"""
from abc import ABC, abstractmethod
from typing import Optional
import numpy as np


class EmbeddingPort(ABC):
    """Abstract Interface định nghĩa contract mã hóa văn bản thành vector embedding."""

    @abstractmethod
    def encode_text(self, queries: list[str]) -> np.ndarray:
        """Encode danh sách câu truy vấn thành mảng vector đặc trưng [N, D] chuẩn hóa L2."""
        ...


class QueryEncodingPort(ABC):
    """Port giving the application layer its query-side text tooling.

    Bundles the encoder lookup with the query helpers (augmentation and Vietnamese -> English
    translation) so services never import the concrete encoder module.
    """

    @abstractmethod
    def get_encoder(self, model_name: Optional[str] = None) -> EmbeddingPort:
        """Return the single shared encoder for model_name (defaults to ACTIVE_MODEL)."""
        ...

    @abstractmethod
    def augment_query(self, query: str, num: int = 3, **kwargs) -> list[str]:
        """Return the list of query strings to embed for one user query."""
        ...

    @abstractmethod
    def translate_vi_to_en(self, query: str) -> str:
        """Translate a Vietnamese query to English (returns the input if unavailable)."""
        ...

    @abstractmethod
    def translate_events_batch(self, events: list[str]) -> list[str]:
        """Translate a list of event descriptions to English, preserving order."""
        ...
