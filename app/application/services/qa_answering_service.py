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
        if self.mongo_repo.db is not None:
            try:
                asr_col = self.mongo_repo.db["asr"]
                for d in candidate_docs:
                    v_id = d.get("video_id") or d.get("L", "")
                    stamp = d.get("frame_stamp")
                    if stamp is None and "frame_id" in d and d.get("fps"):
                        stamp = float(d["frame_id"]) / float(d["fps"])
                    elif stamp is None:
                        stamp = 0.0

                    if v_id and (not d.get("asr_text") or len(str(d.get("asr_text")).strip()) < 10):
                        # Quét các đoạn transcript trong khoảng +/- 15s xung quanh frame
                        asr_cursor = asr_col.find({
                            "video_id": str(v_id),
                            "t_start": {"$lte": stamp + 15.0},
                            "t_end": {"$gte": max(0.0, stamp - 15.0)}
                        }, {"_id": 0, "text": 1}).limit(6)
                        seg_texts = [seg.get("text", "").strip() for seg in asr_cursor if seg.get("text")]
                        if seg_texts:
                            d["asr_text"] = " ".join(seg_texts)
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
