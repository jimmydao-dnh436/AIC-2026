import contextlib
import logging
from typing import Optional, Any
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository

logger = logging.getLogger(__name__)


class SimilarSearchService:
    """Dịch vụ tìm kiếm các khung hình có vector đặc trưng tương đồng với một khung hình mẫu."""

    def __init__(self, qdrant_store: QdrantVectorStore, mongo_repo: MongoMetadataRepository):
        """Khởi tạo vector store và metadata repository."""
        self.qdrant_store = qdrant_store
        self.mongo_repo = mongo_repo

    def search(
        self,
        point_id: str,
        k: int = 100,
        video_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Tìm các khung hình tương tự dựa trên vector của một khung hình tham chiếu."""
        if not point_id:
            return []

        ref_idx = None
        with contextlib.suppress(ValueError):
            ref_idx = int(point_id)

        ref_vector = None
        if ref_idx is not None:
            ref_vector = self.qdrant_store.get_vector_by_idx(ref_idx)

        if ref_vector is None:
            logger.warning("Reference vector for point_id %s not found.", point_id)
            return []

        search_res = self.qdrant_store.vector_search(
            query_vector=ref_vector,
            k=k + 1,
            video_id=video_id,
        )

        matched_indices = [idx for idx, sc in search_res if idx != ref_idx][:k]

        if not matched_indices:
            return []

        return self.mongo_repo.get_by_indices(matched_indices)
