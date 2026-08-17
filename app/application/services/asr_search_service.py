import logging
from typing import Optional, Any
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.application.services.vector_search_service import VectorSearchService

logger = logging.getLogger(__name__)


class ASRSearchService:
    """Dịch vụ tìm kiếm đoạn video dựa trên nội dung lời thoại bóc băng ASR."""

    def __init__(self, mongo_repo: MongoMetadataRepository, qdrant_store: QdrantVectorStore):
        """Khởi tạo repository MongoDB và service tìm kiếm vector Qdrant."""
        self.mongo_repo = mongo_repo
        self.vector_service = VectorSearchService(qdrant_store)

    def search(
        self,
        asr_query: str,
        video_id: Optional[str] = None,
        k: int = 100,
        model_name: str = "beit3",
        use_vector: bool = True,
    ) -> list[dict[str, Any]]:
        """Thực hiện tìm kiếm lời thoại kết hợp Fuzzy Text Search trên MongoDB và Vector Search trên Qdrant."""
        if not asr_query:
            return []

        fuzzy_indices = self.mongo_repo.fuzzy_search(
            asr_text=asr_query,
            video_id=video_id,
            k=k,
        )

        vector_res = []
        if use_vector:
            vector_res = self.vector_service.search(
                query=asr_query,
                k=k,
                model_name=model_name,
                video_id=video_id,
            )

        vector_indices = [idx for idx, score in vector_res]

        final_indices = []
        if fuzzy_indices and vector_indices:
            final_indices = _rrf_combine(vector_indices, fuzzy_indices, k=k)
        elif fuzzy_indices:
            final_indices = fuzzy_indices
        elif vector_indices:
            final_indices = vector_indices

        if not final_indices:
            return []

        return self.mongo_repo.get_by_indices(final_indices[:k])


def _rrf_combine(list1: list[int], list2: list[int], k: int = 100) -> list[int]:
    """Kết hợp và xếp hạng lại 2 danh sách kết quả theo thuật toán Reciprocal Rank Fusion."""
    map1 = {idx: rank for rank, idx in enumerate(list1)}
    map2 = {idx: rank for rank, idx in enumerate(list2)}
    all_indices = set(list1).union(set(list2))

    scores = []
    for idx in all_indices:
        score = 0.0
        if idx in map1:
            score += 1.0 / (100.0 + map1[idx])
        if idx in map2:
            score += 1.0 / (100.0 + map2[idx])
        scores.append((idx, score))

    scores.sort(key=lambda x: x[1], reverse=True)
    return [idx for idx, sc in scores[:k]]
