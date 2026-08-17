import os
import re
import logging
from typing import Optional, Any
import concurrent.futures

from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.application.services.ocr_search_service import OCRSearchService
from app.application.services.asr_search_service import ASRSearchService
from app.application.services.hybrid_search_service import HybridSearchService

logger = logging.getLogger(__name__)


class QAAnsweringService:
    """Động cơ suy luận câu trả lời ngắn và trích xuất bằng chứng cho bài toán Video Question Answering."""

    def __init__(
        self,
        mongo_repo: MongoMetadataRepository,
        qdrant_store: QdrantVectorStore,
        ocr_service: OCRSearchService,
        asr_service: ASRSearchService,
        hybrid_service: HybridSearchService,
    ):
        """Khởi tạo các repository và service phục vụ truy xuất đa kênh."""
        self.mongo_repo = mongo_repo
        self.qdrant_store = qdrant_store
        self.ocr_service = ocr_service
        self.asr_service = asr_service
        self.hybrid_service = hybrid_service

    def answer_question(
        self,
        question: str,
        video_id_filter: Optional[str] = None,
        top_k: int = 10,
    ) -> dict[str, Any]:
        """Tiếp nhận câu hỏi, truy xuất ngữ cảnh đa kênh và suy luận câu trả lời ngắn kèm mã nộp bài."""
        if not question or not question.strip():
            return {
                "ok": False,
                "error": "Câu hỏi không được để trống",
                "answer": "",
                "evidence_frame": None,
                "submission_code": "",
                "candidate_frames": []
            }

        clean_q = question.strip()
        search_terms = self._extract_keywords(clean_q)
        candidate_docs: list[dict[str, Any]] = []

        for term in search_terms[:3]:
            ocr_docs = self.ocr_service.search(ocr_query=term, video_id=video_id_filter, k=5)
            candidate_docs.extend(ocr_docs)

        asr_docs = self.asr_service.search(asr_query=clean_q, video_id=video_id_filter, k=5)
        candidate_docs.extend(asr_docs)

        hybrid_docs = self.hybrid_service.search(query1=clean_q, video_id=video_id_filter, k=10)
        candidate_docs.extend(hybrid_docs)

        seen_idx = set()
        unique_candidates = []
        for doc in candidate_docs:
            idx = doc.get("idx")
            if idx not in seen_idx:
                seen_idx.add(idx)
                unique_candidates.append(doc)

        if not unique_candidates:
            return {
                "ok": True,
                "question": clean_q,
                "answer": "Không tìm thấy thông tin phù hợp trong dữ liệu",
                "evidence_frame": None,
                "submission_code": "",
                "candidate_frames": []
            }

        context_items = []
        for i, d in enumerate(unique_candidates[:10], 1):
            v_id = d.get("video_id") or d.get("L", "")
            f_id = d.get("frame_id", 0)
            stamp = d.get("frame_stamp") or 0.0
            ocr_t = d.get("ocr_text") or ""
            asr_t = d.get("asr_text") or ""
            context_items.append({
                "index": i,
                "doc": d,
                "video_id": v_id,
                "frame_id": f_id,
                "timestamp_ms": int(stamp * 1000),
                "text": f"Video: {v_id}, Frame: {f_id}, OCR: '{ocr_t}', ASR: '{asr_t}'"
            })

        best_answer, best_evidence_idx = self._infer_answer(clean_q, context_items)

        evidence_item = context_items[best_evidence_idx] if context_items else None
        evidence_doc = evidence_item["doc"] if evidence_item else unique_candidates[0]

        best_video_id = evidence_doc.get("video_id") or evidence_doc.get("L", "")
        best_stamp_ms = int((evidence_doc.get("frame_stamp") or 0.0) * 1000)

        clean_ans_for_submit = re.sub(r'[\s\-]+', ' ', best_answer).strip()
        submit_code = f"QA-{clean_ans_for_submit}-{best_video_id}-{best_stamp_ms}"

        return {
            "ok": True,
            "question": clean_q,
            "answer": best_answer,
            "evidence_frame": {
                "video_id": best_video_id,
                "frame_id": evidence_doc.get("frame_id", 0),
                "frame_stamp": evidence_doc.get("frame_stamp", 0.0),
                "timestamp_ms": best_stamp_ms,
                "ocr_text": evidence_doc.get("ocr_text", ""),
                "video_url": evidence_doc.get("video_url", ""),
                "path": evidence_doc.get("path", ""),
            },
            "submission_code": submit_code,
            "candidate_frames": unique_candidates[:top_k]
        }

    def _extract_keywords(self, question: str) -> list[str]:
        """Trích xuất các từ khóa thực thể và danh từ riêng từ câu hỏi tự nhiên."""
        stop_words = {
            "ai", "là", "gì", "ở", "đâu", "nào", "bao", "nhiêu", "mấy", "tại", "sao",
            "như", "thế", "của", "trong", "video", "hình", "ảnh", "cho", "biết",
            "người", "tên", "thì", "được", "có", "những", "cái", "con", "chiếc"
        }
        words = re.findall(r'\b\w+\b', question.lower())
        keywords = [w for w in words if w not in stop_words and len(w) > 1]
        bigrams = [f"{words[i]} {words[i+1]}" for i in range(len(words)-1) if words[i] not in stop_words]
        capitals = re.findall(r'\b[A-ZÀ-Ỵ][a-zà-ỹA-ZÀ-Ỵ0-9_]*\b', question)

        results = capitals + bigrams + keywords
        return list(dict.fromkeys(results)) or [question]

    def _infer_answer(self, question: str, context_items: list[dict]) -> tuple[str, int]:
        """Sử dụng mô hình ngôn ngữ lớn (Gemini) để suy luận câu trả lời ngắn gọn nhất từ ngữ cảnh."""
        if not context_items:
            return "Không tìm thấy dữ liệu", 0

        context_str = "\n".join([f"[{item['index']}] {item['text']}" for item in context_items])

        api_key = os.getenv("GEMINI_API_KEY", "AIzaSyAGJ52LJvwSlZqleiAB3Xioz6vjS-Xm6Mc")
        try:
            from google import genai
            client = genai.Client(api_key=api_key)
            prompt = (
                f"Bạn là hệ thống AI thi cuộc thi Video Question Answering (AIC 2026).\n"
                f"Hãy đọc các thông tin trích xuất từ video dưới đây và trả lời câu hỏi.\n\n"
                f"CÁC ĐOẠN TRÍCH XUẤT TỪ VIDEO:\n{context_str}\n\n"
                f"CÂU HỎI: \"{question}\"\n\n"
                f"QUY TẮC BẮT BUỘC:\n"
                f"1. Trả về đúng 1 dòng theo định dạng: <ĐÁP_ÁN_NGẮN_GỌN> | [Số_thứ_tự_đoạn_bằng_chứng]\n"
                f"2. Đáp án chỉ gồm 1 từ hoặc cụm danh từ/con số ngắn nhất trả lời chính xác câu hỏi (ví dụ: 'Vĩnh Phú', '60 giây', 'Tây Ban Nha', '5.7 cm'). Không giải thích dài dòng.\n"
                f"Ví dụ: Vĩnh Phú | [1]"
            )

            def _call_gemini():
                resp = client.models.generate_content(
                    model="gemini-2.0-flash",
                    contents=prompt,
                )
                return resp.text.strip()

            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(_call_gemini)
                raw_text = future.result(timeout=4.0)

            if "|" in raw_text:
                parts = raw_text.split("|")
                ans = parts[0].strip().strip('"').strip("'")
                idx_match = re.search(r'\d+', parts[1])
                evidence_idx = max(0, int(idx_match.group()) - 1) if idx_match else 0
                if evidence_idx >= len(context_items):
                    evidence_idx = 0
                return ans, evidence_idx
            else:
                return raw_text.strip().split("\n")[0], 0

        except Exception as e:
            logger.warning("Gemini QA reasoning failed (%s). Using heuristic fallback.", e)

        for idx, item in enumerate(context_items):
            doc = item["doc"]
            ocr = doc.get("ocr_text", "")
            if ocr:
                return ocr.split("-")[-1].strip(), idx

        return "Không có đáp án", 0
