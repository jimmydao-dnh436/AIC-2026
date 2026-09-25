import re
import logging
from typing import Optional, Any
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.application.services.vector_search_service import VectorSearchService

logger = logging.getLogger(__name__)


class HybridSearchService:
    """Động cơ Hợp nhất Đa phương thức 3 Chiều (3-Way Multimodal Hybrid Search: Visual Vector 1.2 + OCR 1.0 + ASR 0.8)."""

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
        model_name: str = "jina",
        augment: bool = False,
        video_id: Optional[str] = None,
        k: int = 100,
        skip_llm: bool = True,
        exclude_indices: Optional[set[int]] = None,
        task_mode: str = "kis",
        traffic_filter: Optional[dict[str, float]] = None,
    ) -> list[dict[str, Any]]:
        """Thực hiện tìm kiếm lai (Multimodal Hybrid Search) kết hợp Hình ảnh (Vector), Chữ viết (OCR),
        Lời thoại (ASR), và (2026-09-25) tuỳ chọn thêm luồng thứ 4: thuộc tính Traffic
        Detection/Segmentation (298 video N-collection - vd "chỉ lấy frame có >3 xe hơi").

        Args:
            exclude_indices: Tập hợp các idx (int) của frame cần bỏ qua trong kết quả.
                             Backend sẽ tìm k + len(exclude_indices) kết quả rồi lọc bỏ,
                             đảm bảo kết quả trả về luôn đủ k frame MỚI.
            traffic_filter: dict {tên_field_payload_thật: giá_trị_min}, vd {"det_car_count": 3.0}
                             (đã được router.py._resolve_traffic_filter() ánh xạ từ tên hiển thị
                             "min_car_count" sang tên field thật) - CHỈ áp dụng cho luồng KHÔNG
                             temporal_fuzzy (TRAKE tuần tự không hỗ trợ traffic_filter ở bản này,
                             xem docstring router.py). None/rỗng = không lọc traffic gì cả (hành vi
                             cũ, không đổi).
        """
        # Tính toán k thực tế cần fetch để sau khi loại bỏ blacklist vẫn còn đủ k kết quả
        exclude_set: set[int] = exclude_indices or set()
        k_fetch = k + len(exclude_set) if exclude_set else k

        topk_indices = []
        score_dict: dict[int, float] = {}

        # 1. Nếu có cấu hình temporal_fuzzy (tìm kiếm tuần tự theo thời gian)
        if temporal_fuzzy != -1:
            topk_fuzzy = self.mongo_repo.fuzzy_search(
                detection=detection,
                objects=objects,
                operator=operator,
                text=text,
                asr_text=asr_text,
                video_id=video_id,
                k=k_fetch,
            )
            if not topk_fuzzy:
                return []

            if temporal_fuzzy == 1 and query2:
                topk_faiss2 = self._retrieve_indices(query2, k_fetch, model_name, augment, video_id, language)
                topk_faiss3 = self._retrieve_indices(query3, k_fetch, model_name, augment, video_id, language) if query3 else []
                topk_indices = _rrf_ranking_temporal(topk_fuzzy, topk_faiss2, topk_faiss3)
            elif temporal_fuzzy == 2 and query1:
                topk_faiss1 = self._retrieve_indices(query1, k_fetch, model_name, augment, video_id, language)
                topk_faiss3 = self._retrieve_indices(query3, k_fetch, model_name, augment, video_id, language) if query3 else []
                topk_indices = _rrf_ranking_temporal(topk_faiss1, topk_fuzzy, topk_faiss3)
            elif temporal_fuzzy == 3 and query1 and query2:
                topk_faiss1 = self._retrieve_indices(query1, k_fetch, model_name, augment, video_id, language)
                topk_faiss2 = self._retrieve_indices(query2, k_fetch, model_name, augment, video_id, language)
                topk_indices = _rrf_ranking_temporal(topk_faiss1, topk_faiss2, topk_fuzzy)
            else:
                topk_indices = topk_fuzzy

        else:
            # 2. Xử lý tìm kiếm 3 luồng độc lập
            has_ocr_filter = bool(text or objects or detection)
            has_asr_filter = bool(asr_text and str(asr_text).strip())
            # Nếu có bộ lọc OCR/ASR kèm theo, mở rộng độ sâu ứng viên để bảo đảm các frame khớp chữ/lời thoại không bị cắt bớt
            k_cand = max(k_fetch * 2, 120) if (has_ocr_filter or has_asr_filter) else k_fetch

            # Luồng 1: Hình ảnh (Visual Vector)
            topk_visual = []
            if query1 and str(query1).strip():
                # Tìm kiếm trực tiếp thuần Query Embedding trên Qdrant (không qua LLM)
                topk_visual, score_dict = self._retrieve_temporal_with_scores(
                    query1=str(query1).strip(),
                    query2=query2,
                    query3=query3,
                    k=k_cand,
                    model_name=model_name,
                    augment=bool(augment),
                    video_id=video_id,
                    language=language,
                )

            # Luồng 2: Chữ viết (OCR Text & Object Filter)
            topk_ocr = []
            if has_ocr_filter:
                topk_ocr = self.mongo_repo.fuzzy_search(
                    detection=detection,
                    objects=objects,
                    operator=operator,
                    text=text,
                    asr_text=None,
                    video_id=video_id,
                    k=k_cand,
                )

            # Luồng 3: Lời thoại (ASR Speech)
            topk_asr = []
            if has_asr_filter:
                topk_asr = self.mongo_repo.fuzzy_search(
                    detection=None,
                    objects=None,
                    operator="AND",
                    text=None,
                    asr_text=str(asr_text).strip(),
                    video_id=video_id,
                    k=k_cand,
                )

            # Luồng 4 (2026-09-25): Thuộc tính Traffic Detection/Segmentation (chỉ 298 video
            # N-collection có dữ liệu - xem scripts/ingest_traffic_detections.py). Cùng "hợp đồng
            # trả về" list[int] idx với 3 luồng trên, nên fuse được ngay bằng RRF như 1 nguồn thứ 4,
            # không cần abstraction riêng - xem structured_filter_search() trong qdrant_vector_store.py.
            topk_traffic = []
            if traffic_filter:
                range_filters = {f: (v, None) for f, v in traffic_filter.items()}
                topk_traffic = self.vector_service.qdrant_store.structured_filter_search(
                    range_filters=range_filters, video_id=video_id, k=k_fetch,
                )

            # 3. Hợp nhất Đa Chiều theo cơ chế Conditional Boost (Visual làm gốc, OCR/ASR/Traffic thưởng có điều kiện)
            active_sources = sum([bool(topk_visual), bool(topk_ocr), bool(topk_asr), bool(topk_traffic)])
            if active_sources == 0:
                return []
            elif active_sources == 1:
                topk_indices = topk_visual or topk_ocr or topk_asr or topk_traffic
            else:
                # Đa nguồn: Áp dụng cơ chế RRF trọng số phân cấp toán học chuẩn
                if task_mode == "qa":
                    w_vec = 1.0
                    w_ocr = 1.4
                    w_asr = 1.3
                else:
                    w_vec = 1.2
                    w_ocr = 1.1
                    w_asr = 0.9
                k_const = 60.0

                map_vec = {idx: r for r, idx in enumerate(topk_visual)}
                map_ocr = {idx: r for r, idx in enumerate(topk_ocr)}
                map_asr = {idx: r for r, idx in enumerate(topk_asr)}
                map_traffic = {idx: r for r, idx in enumerate(topk_traffic)}

                all_unique = list(dict.fromkeys(topk_visual + topk_ocr + topk_asr + topk_traffic))
                rrf_scores = {}

                has_visual = bool(topk_visual)
                if has_visual:
                    # Phương án B (chuẩn TRAKE): Visual là Xương Sống (Backbone).
                    # Frame phải có điểm thị giác làm mỏ neo; OCR/ASR/Traffic là điểm thưởng có điều kiện.
                    w_vec = 1.4
                    w_ocr = 0.9 if task_mode == "qa" else 0.8
                    w_asr = 0.8 if task_mode == "qa" else 0.7
                    # Traffic là tín hiệu THUỘC TÍNH có cấu trúc (không mờ như text fuzzy-match), nên
                    # trọng số cao hơn OCR/ASR nhưng thấp hơn visual - đặt giữa w_ocr và w_asr theo plan.
                    w_traffic = 1.3

                    for idx in all_unique:
                        sc = 0.0
                        in_visual = idx in map_vec
                        in_ocr = idx in map_ocr
                        in_asr = idx in map_asr
                        in_traffic = idx in map_traffic

                        if in_visual:
                            # 1. Điểm nền tảng thị giác vững chắc
                            base_visual = w_vec / (k_const + map_vec[idx])
                            sc += base_visual

                            # 2. Thưởng thêm nếu frame này khớp thêm chữ OCR, lời thoại ASR, hoặc
                            # thuộc tính traffic (thứ tự hệ số thưởng: OCR 1.5 > Traffic 1.4 > ASR 1.2)
                            if in_ocr:
                                sc += (w_ocr / (k_const + map_ocr[idx])) * 1.5
                            if in_traffic:
                                sc += (w_traffic / (k_const + map_traffic[idx])) * 1.4
                            if in_asr:
                                sc += (w_asr / (k_const + map_asr[idx])) * 1.2
                        else:
                            # Frame chỉ trúng chữ OCR/ASR/traffic nhưng HOÀN TOÀN KHÔNG có tương đồng thị giác:
                            # Giảm điểm với hệ số sàn 0.35 (giống TRAKE Tầng 1) để tránh lấn át frame hình ảnh chuẩn
                            text_sc = 0.0
                            if in_ocr:
                                text_sc += w_ocr / (k_const + map_ocr[idx])
                            if in_traffic:
                                text_sc += w_traffic / (k_const + map_traffic[idx])
                            if in_asr:
                                text_sc += w_asr / (k_const + map_asr[idx])
                            sc += text_sc * 0.35

                        rrf_scores[idx] = sc
                else:
                    # Không có query hình ảnh (người dùng chỉ tìm thuần OCR/ASR/traffic)
                    w_ocr = 1.0
                    w_asr = 1.0
                    w_traffic = 1.0
                    for idx in all_unique:
                        sc = 0.0
                        if idx in map_ocr:
                            sc += w_ocr / (k_const + map_ocr[idx])
                        if idx in map_asr:
                            sc += w_asr / (k_const + map_asr[idx])
                        if idx in map_traffic:
                            sc += w_traffic / (k_const + map_traffic[idx])
                        rrf_scores[idx] = sc

                sorted_items = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)[:k_fetch]
                topk_indices = [idx for idx, sc in sorted_items]

        if not topk_indices:
            return []

        # 4. Lọc bỏ các frame trong blacklist (exclude_set) trước khi fetch payload
        if exclude_set:
            topk_indices = [idx for idx in topk_indices if idx not in exclude_set]
            logger.debug(
                "Frame blacklist: loại bỏ %d indices, còn lại %d để fetch (cần %d)",
                len(exclude_set), len(topk_indices), k
            )

        # 5. Lấy siêu dữ liệu trực tiếp từ Qdrant Local Payload (< 5ms)
        results = self.vector_service.qdrant_store.get_payload_by_indices(topk_indices[:k])
        if not results:
            results = self.mongo_repo.get_by_indices(topk_indices[:k])

        # 6. Đính kèm điểm tương đồng (similarity score) chuẩn hóa
        max_rrf = max(rrf_scores.values()) if (active_sources > 1 and rrf_scores) else 1.0
        for i, doc in enumerate(results):
            idx = doc.get("idx")
            if active_sources > 1 and idx in rrf_scores:
                doc["score"] = round(float(rrf_scores[idx] / max_rrf), 4)
            elif idx in score_dict:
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
