import logging
from typing import Optional
import numpy as np

from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.infrastructure.embedding.encoders import (
    JinaEncoder, ClipEncoder, Beit3Encoder, translate_vi_to_en, augment_query
)

logger = logging.getLogger(__name__)


class VectorSearchService:
    """Dịch vụ tìm kiếm vector tương đồng trên Qdrant sử dụng mô hình BEiT-3 hoặc CLIP."""

    def __init__(self, qdrant_store: QdrantVectorStore):
        """Khởi tạo các encoder và vector store."""
        self.qdrant_store = qdrant_store
        self.jina_encoder = JinaEncoder()
        self.clip_encoder = ClipEncoder()
        self.beit3_encoder = Beit3Encoder()

    def _get_encoder(self, model_name: str):
        """Chọn mô hình mã hóa đặc trưng phù hợp theo tên model."""
        model_name = (model_name or "jina").lower()
        if model_name == "clip":
            return self.clip_encoder
        elif model_name == "beit3":
            return self.beit3_encoder
        return self.jina_encoder

    def search(
        self,
        query: str,
        k: int = 100,
        model_name: str = "jina",
        video_id: Optional[str] = None,
        augment: bool = False,
        language: str = "Vie",
    ) -> list[tuple[int, float]]:
        """Mã hóa câu truy vấn thành vector và tìm kiếm các khung hình tương đồng nhất trên Qdrant."""
        if not query:
            return []

        text_query = query
        if language != "Eng":
            text_query = translate_vi_to_en(query)

        queries = [text_query]
        if augment:
            queries = augment_query(text_query, num=5)

        encoder = self._get_encoder(model_name)
        embeddings = encoder.encode_text(queries)
        if len(embeddings) == 0:
            return []

        all_results: list[list[tuple[int, float]]] = []
        for i in range(len(embeddings)):
            vec = embeddings[i].tolist()
            res = self.qdrant_store.vector_search(query_vector=vec, k=k, video_id=video_id)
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
