import os
import re
import json
import logging
from typing import Optional, Any
from concurrent.futures import ThreadPoolExecutor

from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.application.services.ocr_search_service import OCRSearchService
from app.application.services.asr_search_service import ASRSearchService
from app.application.services.hybrid_search_service import HybridSearchService

logger = logging.getLogger(__name__)

# Danh sách các model Gemini ưu tiên từ mới nhất đến fallback
GEMINI_MODELS = [
    "gemini-3.6-flash",
    "gemini-2.5-flash",
    "gemini-1.5-flash",
    "gemini-2.0-flash",
    "gemini-1.5-pro",
]


def call_gemini_api(prompt: str, api_key: str) -> Optional[str]:
    """Gọi Google Gemini API với cơ chế tự động thử model khả dụng (Auto Fallback)."""
    if not api_key:
        return None

    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        for model_name in GEMINI_MODELS:
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                if resp and resp.text:
                    return resp.text.strip()
            except Exception as model_err:
                logger.debug("Model %s không khả dụng (%s), thử model tiếp theo...", model_name, model_err)
                continue
    except Exception as e:
        logger.error("Lỗi khi kết nối Google Gemini API: %s", e)
    return None


def parse_query_with_llm(raw_text: str) -> dict[str, Any]:
    """Sử dụng 100% Gemini LLM (không hardcode từ khóa/quy tắc) để phân tích ngữ nghĩa sâu của câu truy vấn thành các luồng tìm kiếm đa phương thức."""
    if not raw_text or not raw_text.strip():
        return {
            "visual_description_en": "",
            "visual_description_vi": "",
            "ocr_keywords": [],
            "asr_keywords": [],
        }

    from dotenv import load_dotenv
    load_dotenv()

    clean_text = raw_text.strip()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        logger.warning("GEMINI_API_KEY chưa được cấu hình trong .env!")
        return {
            "visual_description_en": clean_text,
            "visual_description_vi": clean_text,
            "ocr_keywords": [clean_text],
            "asr_keywords": [clean_text],
        }

    prompt = f"""Bạn là hệ thống AI phân tích truy vấn video đa phương thức (Multimodal Video Retrieval) cho cuộc thi AI Challenge.
Phân tích yêu cầu hoặc câu hỏi sau của người dùng: "{clean_text}"

Hãy trích xuất và trả về đúng 1 JSON object hợp lệ (không kèm bất kỳ văn bản giải thích nào khác):
{{
  "visual_description_en": "Mô tả hình ảnh trực quan khách quan bằng tiếng Anh cho mô hình Text-to-Image (ví dụ: 'a classroom with teacher explaining lessons on the blackboard')",
  "visual_description_vi": "Mô tả hình ảnh trực quan bằng tiếng Việt loại bỏ các từ để hỏi (ví dụ: 'lớp học bài giảng giáo viên trên bảng')",
  "ocr_keywords": ["danh sách 2-4 từ/cụm từ ngắn gọn tiếng Việt có khả năng xuất hiện dưới dạng chữ tiêu đề trên video"],
  "asr_keywords": ["danh sách 2-4 từ/cụm từ ngắn gọn tiếng Việt có khả năng được nói trong lời thoại video"]
}}"""

    raw_resp = call_gemini_api(prompt, api_key)
    if raw_resp:
        m = re.search(r'\{.*\}', raw_resp, re.DOTALL)
        if m:
            try:
                data = json.loads(m.group())
                logger.info("Gemini LLM Query Decomposition: %s", data)
                return data
            except Exception as je:
                logger.warning("JSON parse error: %s", je)

    return {
        "visual_description_en": clean_text,
        "visual_description_vi": clean_text,
        "ocr_keywords": [clean_text],
        "asr_keywords": [clean_text],
    }


class QAAnsweringService:
    """Động cơ suy luận câu trả lời ngắn và trích xuất bằng chứng cho bài toán Video Question Answering dựa hoàn toàn trên LLM."""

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
        top_k: int = 20,
    ) -> dict[str, Any]:
        """Quy trình Video QA chuẩn mực: LLM Phân tích đa luồng -> Đa truy xuất song song (Vector + OCR + ASR) -> LLM Đọc ngữ cảnh thực tế & Trả lời."""
        if not question or not question.strip():
            return {
                "ok": False,
                "error": "Câu hỏi không được để trống",
                "answer": "",
                "evidence_frame": None,
                "submission_code": "",
                "candidate_frames": [],
                "results": [],
            }

        from dotenv import load_dotenv
        load_dotenv()

        clean_q = question.strip()
        api_key = os.getenv("GEMINI_API_KEY", "").strip()

        if not api_key:
            return {
                "ok": False,
                "error": "Chưa cấu hình GEMINI_API_KEY trong file .env!",
                "answer": "",
                "evidence_frame": None,
                "submission_code": "",
                "candidate_frames": [],
                "results": [],
            }

        parsed = parse_query_with_llm(clean_q)
        visual_vi = parsed.get("visual_description_vi") or clean_q
        ocr_kws = parsed.get("ocr_keywords") or []
        asr_kws = parsed.get("asr_keywords") or []

        # 1. Truy xuất đa luồng song song trên 3 kênh dữ liệu
        def _fetch_asr():
            res = []
            for kw in asr_kws:
                if kw and len(kw.strip()) >= 2:
                    docs = self.asr_service.search(asr_query=kw.strip(), video_id=video_id_filter, k=8)
                    res.extend(docs)
            return res

        def _fetch_ocr():
            res = []
            for kw in ocr_kws:
                if kw and len(kw.strip()) >= 2:
                    docs = self.ocr_service.search(ocr_query=kw.strip(), video_id=video_id_filter, k=8)
                    res.extend(docs)
            return res

        def _fetch_vector():
            return self.hybrid_service.search(query1=visual_vi, video_id=video_id_filter, k=top_k, skip_llm=True)

        with ThreadPoolExecutor(max_workers=3) as executor:
            fut_asr = executor.submit(_fetch_asr)
            fut_ocr = executor.submit(_fetch_ocr)
            fut_vec = executor.submit(_fetch_vector)

            asr_results = fut_asr.result()
            ocr_results = fut_ocr.result()
            vector_results = fut_vec.result()

        candidate_docs = asr_results + ocr_results + vector_results

        # 2. Hợp nhất và lọc trùng lặp
        seen_idx = set()
        unique_candidates = []
        for doc in candidate_docs:
            idx = doc.get("idx")
            if idx is not None and idx not in seen_idx:
                seen_idx.add(idx)
                unique_candidates.append(doc)

        if not unique_candidates:
            return {
                "ok": False,
                "error": "Không tìm thấy thông tin phù hợp trong dữ liệu video",
                "question": clean_q,
                "answer": "",
                "evidence_frame": None,
                "submission_code": "",
                "candidate_frames": [],
                "results": [],
            }

        # 3. Bổ sung đầy đủ siêu dữ liệu (video_url, path, frame_stamp, fps) từ Qdrant Local
        all_indices = [int(doc.get("idx")) for doc in unique_candidates if doc.get("idx") is not None]
        payloads = self.qdrant_store.get_payload_by_indices(all_indices)
        payload_map = {int(p.get("idx")): p for p in payloads if p and p.get("idx") is not None}
        for d in unique_candidates:
            idx = d.get("idx")
            if idx is not None and int(idx) in payload_map:
                d.update(payload_map[int(idx)])

        # 4. Gom toàn bộ thông tin ngữ cảnh thực tế (OCR + ASR) của các ứng viên
        context_items = []
        for i, d in enumerate(unique_candidates[:15], 1):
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
                "text": f"Video: {v_id}, Frame: {f_id}, Thời gian: {stamp:.1f}s, Chữ OCR: '{ocr_t}', Lời thoại ASR: '{asr_t}'"
            })

        # 5. Gemini LLM đọc ngữ cảnh thực tế và suy luận câu trả lời chính xác
        best_answer, best_evidence_idx = self._infer_answer_with_llm(clean_q, context_items, api_key)

        if not best_answer:
            return {
                "ok": False,
                "error": "Không thể suy luận được đáp án từ ngữ cảnh video",
                "question": clean_q,
                "answer": "",
                "evidence_frame": None,
                "submission_code": "",
                "candidate_frames": unique_candidates[:top_k],
                "results": [],
            }

        evidence_item = context_items[best_evidence_idx] if best_evidence_idx < len(context_items) else context_items[0]
        evidence_doc = evidence_item["doc"]

        best_video_id = evidence_doc.get("video_id") or evidence_doc.get("L", "")
        best_stamp_ms = int((evidence_doc.get("frame_stamp") or 0.0) * 1000)

        # Định dạng chuẩn nộp bài: QA-<câu trả lời ngắn>-<video_id>-<timestamp_ms>
        clean_ans = re.sub(r'[\s\-_,.]+', ' ', best_answer).strip()
        submit_code = f"QA-{clean_ans}-{best_video_id}-{best_stamp_ms}"

        evidence_data = {
            "video_id": best_video_id,
            "frame_id": evidence_doc.get("frame_id", 0),
            "frame_stamp": evidence_doc.get("frame_stamp", 0.0),
            "timestamp_ms": best_stamp_ms,
            "ocr_text": evidence_doc.get("ocr_text", ""),
            "asr_text": evidence_doc.get("asr_text", ""),
            "video_url": evidence_doc.get("video_url", ""),
            "path": evidence_doc.get("path", ""),
            "score": evidence_doc.get("score", 0.95),
        }

        return {
            "ok": True,
            "question": clean_q,
            "answer": best_answer,
            "evidence_frame": evidence_data,
            "submission_code": submit_code,
            "candidate_frames": unique_candidates[:top_k],
        }

    def _infer_answer_with_llm(self, question: str, context_items: list[dict], api_key: str) -> tuple[Optional[str], int]:
        """Sử dụng 100% Gemini LLM để đọc ngữ cảnh OCR/ASR và trả về đáp án ngắn gọn nhất (không dùng luật cứng)."""
        if not context_items or not api_key:
            return None, 0

        context_str = "\n".join([f"[{item['index']}] {item['text']}" for item in context_items])

        prompt = f"""Bạn là trợ lý AI chuyên gia giải bài toán Video Question Answering (AIC 2026).
Dưới đây là các đoạn thông tin thực tế được trích xuất từ các khung hình và lời thoại video trong cơ sở dữ liệu:

NGỮ CẢNH TRÍCH XUẤT TỪ VIDEO:
{context_str}

CÂU HỎI CỦA NGƯỜI DÙNG: "{question}"

YÊU CẦU TRẢ LỜI:
1. Đọc kỹ ngữ cảnh và tìm đoạn thông tin trả lời đúng nhất cho câu hỏi.
2. Trả về ĐÚNG 1 DÒNG DUY NHẤT theo định dạng: <ĐÁP_ÁN_NGẮN_NHẤT> | [Số_thứ_tự_đoạn]
3. Đáp án phải cực kỳ ngắn gọn (chỉ gồm con số, số lượng người, tên riêng hoặc danh từ ngắn nhất, ví dụ: '4 người thương vong', '3 người bị thương', 'xe tải', 'Vĩnh Phú', '60 giây'). Tuyệt đối không viết câu giải thích dài dòng.
Ví dụ mẫu: 4 người thương vong | [1]"""

        raw_text = call_gemini_api(prompt, api_key)
        if raw_text:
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

        return None, 0
