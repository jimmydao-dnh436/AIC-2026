import os
import logging
from typing import Optional
import numpy as np

from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.infrastructure.embedding.encoders import (
    JinaEncoder, ClipEncoder, Beit3Encoder, augment_query
)

logger = logging.getLogger(__name__)


class VectorSearchService:
    """Dịch vụ tìm kiếm vector tương đồng trên Qdrant — Tối ưu hóa: 1 máy chỉ nạp 1 Model duy nhất lên RAM."""

    def __init__(self, qdrant_store: QdrantVectorStore):
        """Khởi tạo vector store và chỉ nạp DUY NHẤT 1 Model được cấu hình trong ACTIVE_MODEL."""
        self.qdrant_store = qdrant_store
        
        # Đọc cấu hình model cho máy này từ biến môi trường ACTIVE_MODEL (mặc định: jina)
        self.active_model = (os.getenv("ACTIVE_MODEL", "jina") or "jina").strip().lower()
        logger.info("=================================================================")
        logger.info("🎯 KHỞI TẠO SINGLE-MODEL RETRIEVAL: MODEL ACTIVE = [%s]", self.active_model.upper())
        logger.info("=================================================================")

        if self.active_model == "clip":
            self.encoder = ClipEncoder()
        elif self.active_model == "beit3":
            self.encoder = Beit3Encoder()
        else:
            self.active_model = "jina"
            self.encoder = JinaEncoder()

        logger.info("✅ Đã nạp thành công Encoder [%s] duy nhất cho máy này!", self.active_model.upper())

    def search(
        self,
        query: str,
        k: int = 100,
        model_name: Optional[str] = None,
        video_id: Optional[str] = None,
        augment: bool = False,
        language: str = "Vie",
    ) -> list[tuple[int, float]]:
        """Mã hóa câu truy vấn bằng Model đang chạy trên máy này và tìm kiếm trên Qdrant."""
        if not query:
            return []

        text_query = query.strip()
        queries = [text_query]
        if augment:
            queries = augment_query(text_query, num=5)

        # Luôn sử dụng encoder duy nhất đang chạy trên máy này
        embeddings = self.encoder.encode_text(queries)
        if len(embeddings) == 0:
            return []

        all_results: list[list[tuple[int, float]]] = []
        for i in range(len(embeddings)):
            vec = embeddings[i].tolist()
            res = self.qdrant_store.vector_search(
                query_vector=vec,
                k=k,
                video_id=video_id,
                model_name=self.active_model
            )
            all_results.append(res)

        if len(all_results) == 1:
            return all_results[0]
        else:
            return _topk_fusion(all_results, k=k)


def _topk_fusion(all_results: list[list[tuple[int, float]]], k: int = 100) -> list[tuple[int, float]]:
    """Gộp và lấy điểm số cao nhất của từng khung hình từ các câu truy vấn biến thể."""
    score_map: dict[int, float] = {}
    for res_list in all_results:
        for idx, score in res_list:
            if idx not in score_map or score > score_map[idx]:
                score_map[idx] = score

    sorted_res = sorted(score_map.items(), key=lambda x: x[1], reverse=True)
    return sorted_res[:k]
