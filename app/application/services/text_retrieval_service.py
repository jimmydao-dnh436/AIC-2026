# app/application/services/text_retrieval_service.py
"""
Service: Text Retrieval
Xử lý tìm kiếm ngữ nghĩa (semantic search) bằng câu mô tả hình ảnh.

Flow:
  1. Nhận query_text từ API layer
  2. Encode text → vector bằng EmbeddingPort (CLIP / BEiT3)
  3. Gọi VectorStorePort.vector_search() với query vector
  4. Chạy re-ranking (task-aware) nếu cần
  5. Trả về SearchResponse
"""
from app.domain.ports.vector_store_port import VectorStorePort
from app.domain.ports.embedding_port import EmbeddingPort
from app.domain.enums.task_type import TaskType
from app.domain.entities.search_result import SearchResult
from app.application.dto import TextSearchRequest, SearchResponse, KeyframeResponse
from app.application.services.reranking_service import RerankingService


class TextRetrievalService:
    """
    Tìm kiếm ngữ nghĩa bằng vector embedding của text query.
    Đây là search mode chính cho bài toán KIS / QA.
    """

    def __init__(
        self,
        vector_store:  VectorStorePort,
        embedder:      EmbeddingPort,
        reranker:      RerankingService,
    ):
        self._store    = vector_store
        self._embedder = embedder
        self._reranker = reranker

    async def search(self, req: TextSearchRequest) -> SearchResponse:
        # 1. Encode query text thành vector
        query_vector = await self._embedder.encode_text(req.query_text)

        # 2. Vector search từ Qdrant
        candidates: list[SearchResult] = await self._store.vector_search(
            query_vector=query_vector,
            top_k=req.top_k * 5,    # Lấy nhiều hơn để re-rank
            video_id=req.video_id_filter,
        )

        # 3. Re-ranking theo task type
        ranked = self._reranker.rerank(candidates, task_type=req.task_type)
        ranked = ranked[:req.top_k]

        return _to_response(ranked, {
            "mode": "text",
            "query": req.query_text,
            "model": req.model,
            "task_type": req.task_type,
        })
