# app/domain/ports/vector_store_port.py
"""
Port (Abstract Interface) — Vector Store
Định nghĩa contract mà tầng Service sử dụng để tương tác với Vector Database.
Tầng Infrastructure (Qdrant) sẽ implement interface này.

→ Giúp Domain/Service layer hoàn toàn độc lập với Qdrant.
"""
from abc import ABC, abstractmethod
from typing import Optional
from app.domain.entities.keyframe import Keyframe
from app.domain.entities.search_result import SearchResult


class VectorStorePort(ABC):

    @abstractmethod
    async def upsert(self, keyframe: Keyframe, vector: list[float]) -> str:
        """Lưu hoặc cập nhật 1 keyframe (vector + payload) vào database.
        Trả về point_id."""
        ...

    @abstractmethod
    async def vector_search(
        self,
        query_vector: list[float],
        top_k: int = 10,
        video_id: Optional[str] = None,
    ) -> list[SearchResult]:
        """Vector similarity search (ANN) — dùng cho Text Retrieval và Similar Frame."""
        ...

    @abstractmethod
    async def fulltext_search(
        self,
        field: str,           # "ocr_text" hoặc "asr_text"
        query: str,
        top_k: int = 10,
        video_id: Optional[str] = None,
    ) -> list[SearchResult]:
        """Full-text search (BM25) trên payload field — dùng cho OCR/ASR Search."""
        ...

    @abstractmethod
    async def get_by_id(self, point_id: str) -> Optional[Keyframe]:
        """Lấy 1 keyframe theo point_id — dùng khi cần lấy vector để similar search."""
        ...

    @abstractmethod
    async def list_video_ids(self) -> list[str]:
        """Lấy danh sách tất cả video_id distinct trong collection."""
        ...
