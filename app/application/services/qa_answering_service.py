import os
import logging
from typing import Optional, Any

from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.application.services.ocr_search_service import OCRSearchService
from app.application.services.asr_search_service import ASRSearchService
from app.application.services.hybrid_search_service import HybridSearchService

logger = logging.getLogger(__name__)


class QAAnsweringService:
    """
    Động cơ Truy xuất Khung hình Bằng chứng QA Thuần Embedding & Đa phương thức (Evidence Frame Retrieval Engine).
    Hoàn toàn không phụ thuộc LLM - Phản hồi siêu tốc < 0.05s - Trả về đầy đủ Top-K theo người dùng chọn.
    """

    def __init__(
        self,
        mongo_repo: MongoMetadataRepository,
        qdrant_store: QdrantVectorStore,
        ocr_service: OCRSearchService,
        asr_service: ASRSearchService,
        hybrid_service: HybridSearchService,
    ):
        self.mongo_repo = mongo_repo
        self.qdrant_store = qdrant_store
        self.ocr_service = ocr_service
        self.asr_service = asr_service
        self.hybrid_service = hybrid_service

    def answer_question(
        self,
        question: str,
        video_id_filter: Optional[str] = None,
        ocr_query: Optional[str] = None,
        asr_query: Optional[str] = None,
        model_name: str = "beit3",
        top_k: int = 50,
        exclude_indices: Optional[set[int]] = None,
    ) -> dict[str, Any]:
        """
        Truy xuất Top-K khung hình ứng viên bằng chứng cho bài toán Video QA:
        - Nếu có ocr_query hoặc asr_query: Tự động chạy 3-Way Multimodal Hybrid Search.
        - Nếu để trống: Chạy Pure Vector Search trên Qdrant HNSW Index.
        - Tự động nạp đầy đủ đoạn hội thoại ASR theo timestamp để người dùng quan sát và tự trả lời.
        """
        if not question or not question.strip():
            return {
                "ok": False,
                "error": "Câu hỏi không được để trống",
                "question": "",
                "evidence_frame": None,
                "candidate_frames": [],
                "results": [],
            }

        clean_q = question.strip()
        clean_ocr = ocr_query.strip() if ocr_query and ocr_query.strip() else None
        clean_asr = asr_query.strip() if asr_query and asr_query.strip() else None

        # 1. Truy xuất đa phương thức qua HybridSearchService (Tốc độ < 0.05s)
        candidate_docs = self.hybrid_service.search(
            query1=clean_q,
            text=clean_ocr,
            asr_text=clean_asr,
            video_id=video_id_filter,
            model_name=model_name,
            k=top_k,
            augment=False,
            skip_llm=True,
            exclude_indices=exclude_indices,
        )

        if not candidate_docs:
            return {
                "ok": False,
                "error": "Không tìm thấy khung hình phù hợp trong cơ sở dữ liệu video",
                "question": clean_q,
                "evidence_frame": None,
                "candidate_frames": [],
                "results": [],
            }

        # 2. Bổ sung siêu dữ liệu chi tiết từ Qdrant Local Payload
        all_indices = [int(doc.get("idx")) for doc in candidate_docs if doc.get("idx") is not None]
        payloads = self.qdrant_store.get_payload_by_indices(all_indices)
        payload_map = {int(p.get("idx")): p for p in payloads if p and p.get("idx") is not None}
        for d in candidate_docs:
            idx = d.get("idx")
            if idx is not None and int(idx) in payload_map:
                d.update(payload_map[int(idx)])

        # 3. Tự động nạp Lời thoại ASR theo Timestamp cho các khung hình
        asr_col = getattr(self.mongo_repo, "asr_collection", None)
        if asr_col is None and self.mongo_repo.db is not None:
            asr_col = self.mongo_repo.db.get("asr")

        if asr_col is not None:
            try:
                video_ranges: dict[str, list[float]] = {}
                for d in candidate_docs:
                    v_id = d.get("video_id") or d.get("L", "")
                    stamp = d.get("frame_stamp")
                    if stamp is None and "frame_id" in d and d.get("fps"):
                        try:
                            stamp = float(d["frame_id"]) / float(d["fps"])
                        except (ValueError, ZeroDivisionError):
                            stamp = 0.0
                    elif stamp is None:
                        stamp = 0.0
                    d["_computed_stamp"] = stamp

                    if v_id and (not d.get("asr_text") or len(str(d.get("asr_text")).strip()) < 10):
                        v_str = str(v_id)
                        if v_str not in video_ranges:
                            video_ranges[v_str] = [stamp, stamp]
                        else:
                            video_ranges[v_str][0] = min(video_ranges[v_str][0], stamp)
                            video_ranges[v_str][1] = max(video_ranges[v_str][1], stamp)

                if video_ranges:
                    or_filters = [
                        {
                            "video_id": vid,
                            "t_start": {"$lte": max_s + 15.0},
                            "t_end": {"$gte": max(0.0, min_s - 15.0)},
                        }
                        for vid, (min_s, max_s) in video_ranges.items()
                    ]
                    asr_query = {"$or": or_filters} if len(or_filters) > 1 else or_filters[0]
                    asr_cursor = asr_col.find(
                        asr_query,
                        {"_id": 0, "video_id": 1, "t_start": 1, "t_end": 1, "text": 1}
                    ).limit(300)

                    asr_by_video: dict[str, list[dict[str, Any]]] = {}
                    for seg in asr_cursor:
                        vid = seg.get("video_id")
                        if vid:
                            asr_by_video.setdefault(str(vid), []).append(seg)

                    for d in candidate_docs:
                        v_id = d.get("video_id") or d.get("L", "")
                        if v_id and (not d.get("asr_text") or len(str(d.get("asr_text")).strip()) < 10):
                            stamp = d.get("_computed_stamp", 0.0)
                            matching_texts: list[str] = []
                            for seg in asr_by_video.get(str(v_id), []):
                                t_s = float(seg.get("t_start", 0.0))
                                t_e = float(seg.get("t_end", 0.0))
                                if t_s <= stamp + 15.0 and t_e >= max(0.0, stamp - 15.0):
                                    t = seg.get("text", "").strip()
                                    if t and t not in matching_texts:
                                        matching_texts.append(t)
                                if len(matching_texts) >= 6:
                                    break
                            if matching_texts:
                                d["asr_text"] = " ".join(matching_texts)

                for d in candidate_docs:
                    d.pop("_computed_stamp", None)
            except Exception as e:
                logger.debug("Enrich ASR context error: %s", e)

        # 4. Gắn cấu trúc định dạng chuẩn BTC cho từng candidate frame
        for cand in candidate_docs:
            v_id = cand.get("video_id", "")
            f_id = cand.get("frame_id", 0)
            cand["answer"] = ""
            cand["submission_code"] = f'{v_id}, {f_id}, ""'

        evidence_frame = candidate_docs[0] if candidate_docs else None

        return {
            "ok": True,
            "question": clean_q,
            "evidence_frame": evidence_frame,
            "candidate_frames": candidate_docs,
            "results": candidate_docs,
            "top_k": len(candidate_docs),
        }
