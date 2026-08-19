import re
import logging
from typing import Optional, Any
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.application.services.vector_search_service import VectorSearchService

logger = logging.getLogger(__name__)


class HybridSearchService:
    """Hợp nhất tìm kiếm ngữ nghĩa vector trên Qdrant và tìm kiếm mờ metadata trên MongoDB."""

    def __init__(
        self,
        mongo_repo: MongoMetadataRepository,
        qdrant_store: QdrantVectorStore,
        vector_service: Optional[VectorSearchService] = None,
    ):
        """Khởi tạo kho lưu trữ MongoDB và dịch vụ tìm kiếm vector Qdrant."""
        self.mongo_repo = mongo_repo
        self.vector_service = vector_service or VectorSearchService(qdrant_store)

    def search(
        self,
        query1: Optional[str] = None,
        query2: Optional[str] = None,
        query3: Optional[str] = None,
        detection: Optional[list[str]] = None,
        objects: Optional[list[str]] = None,
        operator: str = "AND",
        text: Optional[str] = None,
        asr_text: Optional[str] = None,
        temporal_fuzzy: int = -1,
        language: str = "Vie",
        model_name: str = "beit3",
        augment: bool = False,
        video_id: Optional[str] = None,
        k: int = 100,
        skip_llm: bool = True,
    ) -> list[dict[str, Any]]:
        """Thực hiện tìm kiếm lai (Hybrid Search) kết hợp giữa Vector Qdrant, MongoDB Fuzzy và Temporal Re-ranking."""
        topk_indices = []
        score_dict: dict[int, float] = {}

        if temporal_fuzzy != -1:
            topk_fuzzy = self.mongo_repo.fuzzy_search(
                detection=detection,
                objects=objects,
                operator=operator,
                text=text,
                asr_text=asr_text,
                video_id=video_id,
                k=k,
            )
            if not topk_fuzzy:
                return []

            if temporal_fuzzy == 1 and query2:
                topk_faiss2 = self._retrieve_indices(query2, k, model_name, augment, video_id, language)
                topk_faiss3 = self._retrieve_indices(query3, k, model_name, augment, video_id, language) if query3 else []
                topk_indices = _rrf_ranking_temporal(topk_fuzzy, topk_faiss2, topk_faiss3)
            elif temporal_fuzzy == 2 and query1:
                topk_faiss1 = self._retrieve_indices(query1, k, model_name, augment, video_id, language)
                topk_faiss3 = self._retrieve_indices(query3, k, model_name, augment, video_id, language) if query3 else []
                topk_indices = _rrf_ranking_temporal(topk_faiss1, topk_fuzzy, topk_faiss3)
            elif temporal_fuzzy == 3 and query1 and query2:
                topk_faiss1 = self._retrieve_indices(query1, k, model_name, augment, video_id, language)
                topk_faiss2 = self._retrieve_indices(query2, k, model_name, augment, video_id, language)
                topk_indices = _rrf_ranking_temporal(topk_faiss1, topk_faiss2, topk_fuzzy)
            else:
                topk_indices = topk_fuzzy

        else:
            search_ocr = text
            search_asr = asr_text
            target_query = query1

            # Chỉ gọi LLM phân tích nếu người dùng bật augment=True hoặc không skip_llm
            if not skip_llm and not search_ocr and not search_asr and query1:
                from app.application.services.qa_answering_service import parse_query_with_llm
                llm_parsed = parse_query_with_llm(query1)
                ocr_kws = llm_parsed.get("ocr_keywords") or []
                asr_kws = llm_parsed.get("asr_keywords") or []
                if ocr_kws:
                    search_ocr = ocr_kws[0]
                if asr_kws:
                    search_asr = asr_kws[0]
                if llm_parsed.get("visual_description_vi"):
                    target_query = llm_parsed["visual_description_vi"]

            topk_faiss = []
            if target_query:
                topk_faiss, score_dict = self._retrieve_temporal_with_scores(
                    query1=target_query, query2=query2, query3=query3,
                    k=k, model_name=model_name, augment=augment, video_id=video_id, language=language
                )

            # Tối ưu: Bỏ qua fuzzy_search nếu không có điều kiện lọc text/objects nào
            has_filter = bool(search_ocr or search_asr or detection or objects)
            topk_fuzzy = []
            if has_filter:
                topk_fuzzy = self.mongo_repo.fuzzy_search(
                    detection=detection,
                    objects=objects,
                    operator=operator,
                    text=search_ocr,
                    asr_text=search_asr,
                    video_id=video_id,
                    k=k,
                )

            if not topk_fuzzy:
                topk_indices = topk_faiss
            elif not topk_faiss:
                topk_indices = topk_fuzzy
            else:
                mapping = {idx: rank for rank, idx in enumerate(topk_fuzzy)}
                idx_set = set(topk_fuzzy)
                reranking = []
                for i, idx in enumerate(topk_faiss):
                    if idx in idx_set:
                        reranking.append((idx, 1.0 / (100 + i) + 1.0 / (100 + mapping[idx])))
                    else:
                        reranking.append((idx, 1.0 / (100 + i)))
                reranking.sort(key=lambda x: x[1], reverse=True)
                topk_indices = [idx for idx, sc in reranking]

        if not topk_indices:
            return []

        # Lấy payload trực tiếp từ Qdrant Local (< 5ms)
        results = self.vector_service.qdrant_store.get_payload_by_indices(topk_indices[:k])
        if not results:
            results = self.mongo_repo.get_by_indices(topk_indices[:k])

        # Đính kèm điểm tương đồng (similarity score) trực tiếp mà không cần tính lại vector
        for i, doc in enumerate(results):
            idx = doc.get("idx")
            if idx in score_dict:
                raw_s = score_dict[idx]
                doc["score"] = round(float(max(0.0, min(1.0, (raw_s + 1.0) / 2.0 if raw_s < 0 else raw_s))), 4)
            else:
                doc["score"] = round(float(max(0.1, 1.0 - (i * 0.015))), 4)

        return results

    def _retrieve_indices(self, query: str, k: int, model_name: str, augment: bool, video_id: Optional[str], language: str) -> list[int]:
        """Truy xuất danh sách các chỉ số idx keyframe dựa trên vector tương đồng."""
        res = self.vector_service.search(query=query, k=k, model_name=model_name, video_id=video_id, augment=augment, language=language)
        return [idx for idx, sc in res]

    def _retrieve_temporal_with_scores(
        self,
        query1: str,
        query2: Optional[str],
        query3: Optional[str],
        k: int,
        model_name: str,
        augment: bool,
        video_id: Optional[str],
        language: str,
    ) -> tuple[list[int], dict[int, float]]:
        """Truy xuất và tái sắp xếp theo cửa sổ thời gian trượt kèm theo từ điển điểm số."""
        res1 = self.vector_service.search(query=query1, k=k, model_name=model_name, video_id=video_id, augment=augment, language=language)
        if not res1:
            return [], {}

        score_dict = {idx: sc for idx, sc in res1}
        topk_ids1 = [idx for idx, sc in res1]
        topk_sims1 = [sc for idx, sc in res1]

        if query2 is None:
            return topk_ids1, score_dict

        res2 = self.vector_service.search(query=query2, k=k, model_name=model_name, video_id=video_id, augment=augment, language=language)
        topk_ids2 = [idx for idx, sc in res2]
        topk_sims2 = [sc for idx, sc in res2]

        topk_ids3, topk_sims3 = [], []
        if query3 is not None:
            res3 = self.vector_service.search(query=query3, k=k, model_name=model_name, video_id=video_id, augment=augment, language=language)
            topk_ids3 = [idx for idx, sc in res3]
            topk_sims3 = [sc for idx, sc in res3]

        map2 = {idx: r for r, idx in enumerate(topk_ids2)}
        map3 = {idx: r for r, idx in enumerate(topk_ids3)}
        set_ids2 = set(topk_ids2)
        set_ids3 = set(topk_ids3)

        reranking = []
        for i, idx1 in enumerate(topk_ids1):
            max_sim = 0.0
            for offset in range(10):
                temp_sim1 = topk_sims1[i]
                if idx1 + offset in set_ids2:
                    temp_sim1 += topk_sims2[map2[idx1 + offset]]
                    temp_sim2 = 0.0
                    if query3 is not None:
                        for offset2 in range(10):
                            if idx1 + offset + offset2 in set_ids3:
                                temp_sim2 = max(temp_sim2, topk_sims3[map3[idx1 + offset + offset2]])
                    temp_sim1 += temp_sim2
                max_sim = max(max_sim, temp_sim1)
            reranking.append(max_sim)

        zipped = sorted(zip(topk_ids1, reranking), key=lambda x: x[1], reverse=True)
        return [idx for idx, sc in zipped], score_dict


def _rrf_ranking_temporal(topk1: list[int], topk2: list[int], topk3: list[int], wd: int = 10) -> list[int]:
    """Tính điểm xếp hạng tổng hợp Reciprocal Rank Fusion kết hợp cửa sổ thời gian trượt."""
    if not topk1:
        return []

    map2 = {idx: r for r, idx in enumerate(topk2)}
    map3 = {idx: r for r, idx in enumerate(topk3)}
    set_idx2 = set(topk2)
    set_idx3 = set(topk3)

    reranking = []
    for i, idx1 in enumerate(topk1):
        score = 1.0 / (100.0 + i)
        for offset1 in range(wd):
            if idx1 + offset1 in set_idx2:
                score += 1.0 / (100.0 + map2[idx1 + offset1])
                for offset2 in range(wd):
                    if idx1 + offset1 + offset2 in set_idx3:
                        score += 1.0 / (100.0 + map3[idx1 + offset1 + offset2])
        reranking.append(score)

    zipped = sorted(zip(topk1, reranking), key=lambda x: x[1], reverse=True)
    return [idx for idx, sc in zipped]
