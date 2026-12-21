import os
import logging
from typing import Optional
import numpy as np
from collections import OrderedDict
from threading import RLock

from app.domain.ports.embedding_port import QueryEncodingPort
from app.domain.ports.vector_store_port import VectorStorePort

logger = logging.getLogger(__name__)


class VectorSearchService:
    """Dịch vụ tìm kiếm vector tương đồng trên Qdrant — Tối ưu hóa: 1 máy chỉ nạp 1 Model duy nhất lên RAM."""

    def __init__(self, qdrant_store: VectorStorePort, query_encoding: QueryEncodingPort):
        """Khởi tạo vector store và chỉ nạp DUY NHẤT 1 Model được cấu hình trong ACTIVE_MODEL."""
        self.qdrant_store = qdrant_store
        self.query_encoding = query_encoding

        # Đọc cấu hình model cho máy này từ biến môi trường ACTIVE_MODEL (mặc định: jina)
        self.active_model = (os.getenv("ACTIVE_MODEL", "jina") or "jina").strip().lower()
        logger.info("=================================================================")
        logger.info("[INIT] KHOI TAO SINGLE-MODEL RETRIEVAL: MODEL ACTIVE = [%s]", self.active_model.upper())
        logger.info("=================================================================")

        self.encoder = self.query_encoding.get_encoder(self.active_model)
        self._query_cache = OrderedDict()
        self._query_cache_lock = RLock()
        logger.info("[OK] Da nap thanh cong Encoder [%s] duy nhat cho may nay!", self.active_model.upper())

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
            queries = self.query_encoding.augment_query(text_query, num=5)

        # Luôn sử dụng encoder duy nhất đang chạy trên máy này
        embeddings = self._encode_queries(queries)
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
        return _topk_fusion(all_results, k=k)

    def _encode_queries(self, queries):
        """Bounded in-memory embedding cache; database results are never cached.

        Filter changes and repeat searches reuse model work but still query live data.
        Encoder identity prevents reuse after swapping a checkpoint in this process.
        """
        keys = [(id(self.encoder), text) for text in queries]
        with self._query_cache_lock:
            cached = {key: self._query_cache[key] for key in keys if key in self._query_cache}
            for key in cached:
                self._query_cache.move_to_end(key)
        missing = list(dict.fromkeys(key for key in keys if key not in cached))
        if missing:
            encoded = self.encoder.encode_text([text for _, text in missing])
            if len(encoded) != len(missing):
                raise ValueError('Encoder returned an unexpected number of query vectors')
            with self._query_cache_lock:
                # Lengths were verified equal above, so strict=True cannot raise here.
                for key, vec in zip(missing, encoded, strict=True):
                    cached[key] = np.asarray(vec, dtype=np.float32).copy()
                    self._query_cache[key] = cached[key]
                    self._query_cache.move_to_end(key)
                while len(self._query_cache) > 128:
                    self._query_cache.popitem(last=False)
        return np.asarray([cached[key] for key in keys], dtype=np.float32)


def _topk_fusion(all_results: list[list[tuple[int, float]]], k: int = 100) -> list[tuple[int, float]]:
    """Gộp và lấy điểm số cao nhất của từng khung hình từ các câu truy vấn biến thể."""
    score_map: dict[int, float] = {}
    for res_list in all_results:
        for idx, score in res_list:
            if idx not in score_map or score > score_map[idx]:
                score_map[idx] = score

    sorted_res = sorted(score_map.items(), key=lambda x: x[1], reverse=True)
    return sorted_res[:k]
