# app/domain/ports/vector_store_port.py
"""
Port (Abstract Interface) — Vector Store
Định nghĩa contract mà tầng Service sử dụng để tương tác với Vector Database.
Tầng Infrastructure (Qdrant) sẽ implement interface này.

→ Giúp Domain/Service layer hoàn toàn độc lập với Qdrant.
"""
from abc import ABC, abstractmethod
from typing import Optional, Any
import numpy as np


class VectorStorePort(ABC):
    """Port (Abstract Interface) định nghĩa contract cho Vector Store (Qdrant)."""

    @abstractmethod
    def vector_search(
        self,
        query_vector: list[float],
        k: int = 100,
        video_id: Optional[str] = None,
        model_name: str = "jina",
    ) -> list[tuple[int, float]]:
        """ANN vector similarity search."""
        ...

    @abstractmethod
    def get_payload_by_indices(self, indices: list[int]) -> list[dict[str, Any]]:
        """Lấy danh sách payload metadata theo danh sách idx."""
        ...

    @abstractmethod
    def get_vector_by_idx(self, idx: int, model_name: str = "jina") -> Optional[list[float]]:
        """Lấy vector embedding của 1 keyframe theo idx."""
        ...

    @abstractmethod
    def video_matrix(self, video_id: str, using: str = "jina") -> tuple[list[int], list[int], list[dict], np.ndarray]:
        """Lấy toàn bộ keyframe của 1 video cùng ma trận vector đặc trưng [T, D]."""
        ...

    @abstractmethod
    def temporal_neighbors(self, video_id: str, keyframe_order: int, window: int = 10) -> list[dict]:
        """Lấy danh sách các keyframe lân cận theo thứ tự thời gian."""
        ...

    @abstractmethod
    def upsert_point(self, idx: int, vector: list[float], payload: Optional[dict[str, Any]] = None) -> bool:
        """Nạp một keyframe vector và payload vào collection."""
        ...

    @abstractmethod
    def set_payload_batch(self, updates: dict[str, dict[str, Any]]) -> int:
        """Merge thêm các trường payload vào các điểm đã tồn tại (KHÔNG cần vector).

        Args:
            updates: {point_id (str): {field: value, ...}} - mỗi point_id được set_payload
                     riêng với đúng bộ field của nó (giá trị khác nhau giữa các điểm).

        Trả về số điểm đã cập nhật thành công.
        """
        ...

    @abstractmethod
    def structured_filter_search(
        self,
        range_filters: dict[str, tuple[Optional[float], Optional[float]]],
        video_id: Optional[str] = None,
        k: int = 100,
    ) -> list[int]:
        """Lọc theo các điều kiện khoảng số (Range) trên payload (vd: det_car_count >= 3),
        trả về danh sách idx khớp - cùng "hợp đồng trả về" với mongo_repo.fuzzy_search(),
        để cắm thẳng vào cơ chế hợp nhất RRF hiện có trong HybridSearchService."""
        ...

    @abstractmethod
    def get_available_vectors(self) -> set[str]:
        """Return the named vectors (e.g. jina, clip, beit3) present in the collection."""
        ...

    @abstractmethod
    def list_video_ids(self) -> list[str]:
        """Return every distinct video_id in the vector store, regardless of OCR/ASR ingest."""
        ...

    @abstractmethod
    def keyframes_for_asr_span(self, span: dict, limit: int = 100) -> list[dict]:
        """Return indexed keyframe payloads inside an ASR span (video_id plus frame/time bounds)."""
        ...

    @abstractmethod
    def group_search_video_ids(
        self,
        query_vector: list[float],
        using: str,
        limit: int,
    ) -> Optional[list[str]]:
        """Group-by-video ANN search: return video ids ordered by their best-matching keyframe.

        One keyframe per video is considered (group_size=1), so the result lists distinct videos.
        Returns None when grouped search is unavailable (no connection or the query failed);
        callers then fall back to vector_search.
        """
        ...
