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


def get_gemini_models() -> list[str]:
    """Danh sách các model Gemini theo thứ tự ưu tiên: cấu hình .env -> các model active -> fallback."""
    from dotenv import load_dotenv
    load_dotenv()
    configured = os.getenv("GEMINI_MODEL", "gemini-3.7-flash").strip()
    defaults = [
        "gemini-3.7-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.6-flash",
        "gemini-flash-lite-latest",
        "gemini-flash-latest",
    ]
    models = [configured] if configured else []
    for m in defaults:
        if m not in models:
            models.append(m)
    return models


def call_gemini_api(prompt: str, api_key: str) -> Optional[str]:
    """Gọi Google Gemini API với cơ chế tự động thử model khả dụng (Auto Fallback đa tầng)."""
    if not api_key:
        return None

    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        for model_name in get_gemini_models():
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                if resp and resp.text:
                    return resp.text.strip()
            except Exception as model_err:
                logger.debug("Model %s không khả dụng hoặc bận (%s), thử model tiếp theo...", model_name, model_err)
                continue
    except Exception as e:
        logger.error("Lỗi khi kết nối Google Gemini API: %s", e)
    return None


def parse_query_with_llm(raw_text: str) -> dict[str, Any]:
    """Sử dụng 100% LLM để phân tích ngữ nghĩa sâu, tách mô tả hình ảnh và thực thể đặc thù (hoàn toàn không hardcode)."""
    if not raw_text or not raw_text.strip():
        return {
            "visual_description_en": "",
            "visual_description_vi": "",
            "ocr_keywords": [],
            "asr_keywords": [],
            "is_visual_dominant": True,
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
            "ocr_keywords": [],
            "asr_keywords": [],
            "is_visual_dominant": True,
        }

    prompt = f"""Bạn là hệ thống AI phân tích truy vấn video đa phương thức cho cuộc thi AI Challenge.
Hãy phân tích câu hỏi/yêu cầu sau của người dùng: "{clean_text}"

Nhiệm vụ:
1. "visual_description_vi": Mô tả hình ảnh trực quan khách quan (bối cảnh, con người, trang phục, màu sắc, đồ vật, hành động), loại bỏ các từ để hỏi hoặc yêu cầu trả lời.
2. "visual_description_en": Dịch mô tả hình ảnh trực quan trên sang tiếng Anh súc tích cho mô hình Text-to-Image.
3. "ocr_keywords": Danh sách các từ khóa có khả năng xuất hiện dưới dạng chữ trên video (tiêu đề, biển hiệu, phụ đề, chữ hiển thị).
4. "asr_keywords": Danh sách các từ khóa có khả năng được nhắc đến trong lời thoại video.

Trả về ĐÚNG 1 JSON object hợp lệ:
{{
  "visual_description_en": "mô tả hình ảnh trực quan tiếng Anh",
  "visual_description_vi": "mô tả hình ảnh trực quan tiếng Việt",
  "ocr_keywords": ["từ khóa 1", "từ khóa 2"],
  "asr_keywords": ["từ khóa 1", "từ khóa 2"]
}}"""

    raw_resp = call_gemini_api(prompt, api_key)
    if raw_resp:
        m = re.search(r'\{.*\}', raw_resp, re.DOTALL)
        if m:
            try:
                data = json.loads(m.group())
                logger.info("Gemini LLM Adaptive Query Decomposition: %s", data)
                return data
            except Exception as je:
                logger.warning("JSON parse error: %s", je)

    return {
        "visual_description_en": clean_text,
        "visual_description_vi": clean_text,
        "ocr_keywords": [],
        "asr_keywords": [],
        "is_visual_dominant": True,
    }


def reciprocal_rank_fusion(
    vector_results: list[dict[str, Any]],
    ocr_results: list[dict[str, Any]],
    asr_results: list[dict[str, Any]],
    top_k: int = 50,
    k_const: int = 60,
) -> list[dict[str, Any]]:
    """
    Thuật toán Reciprocal Rank Fusion (RRF) chuẩn quốc tế:
    Hợp nhất điểm xếp hạng chéo giữa Visual Vector (Hình ảnh) + OCR (Chữ viết) + ASR (Lời thoại).
    Hoàn toàn dựa trên toán học xác suất xếp hạng, không hardcode bất kỳ quy tắc nào.
    """
    scores: dict[int, float] = {}
    doc_map: dict[int, dict[str, Any]] = {}

    w_vec = 1.2
    w_ocr = 1.0
    w_asr = 0.8

    # 1. Điểm từ luồng Visual Vector Search
    for rank, doc in enumerate(vector_results, start=1):
        idx = doc.get("idx")
        if idx is not None:
            idx = int(idx)
            scores[idx] = scores.get(idx, 0.0) + (w_vec / (k_const + rank))
            if idx not in doc_map:
                doc_map[idx] = doc

    # 2. Điểm từ luồng OCR Text Search
    for rank, doc in enumerate(ocr_results, start=1):
        idx = doc.get("idx")
        if idx is not None:
            idx = int(idx)
            scores[idx] = scores.get(idx, 0.0) + (w_ocr / (k_const + rank))
            if idx not in doc_map:
                doc_map[idx] = doc
            else:
                if not doc_map[idx].get("ocr_text") and doc.get("ocr_text"):
                    doc_map[idx]["ocr_text"] = doc.get("ocr_text")

    # 3. Điểm từ luồng ASR Audio Search
    for rank, doc in enumerate(asr_results, start=1):
        idx = doc.get("idx")
        if idx is not None:
            idx = int(idx)
            scores[idx] = scores.get(idx, 0.0) + (w_asr / (k_const + rank))
            if idx not in doc_map:
                doc_map[idx] = doc
            else:
                if not doc_map[idx].get("asr_text") and doc.get("asr_text"):
                    doc_map[idx]["asr_text"] = doc.get("asr_text")

    if not scores:
        return []

    # 4. Sắp xếp theo điểm RRF giảm dần
    sorted_items = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k]
    max_score = sorted_items[0][1] if sorted_items else 1.0

    ranked_docs = []
    for idx, raw_score in sorted_items:
        d = doc_map[idx]
        # Chuẩn hóa điểm số hiển thị về khoảng [0.55, 0.99]
        norm_score = 0.55 + 0.44 * (raw_score / max_score)
        d["score"] = round(float(norm_score), 4)
        ranked_docs.append(d)

    return ranked_docs


def extract_smart_heuristic_answer(question: str, context_items: list[dict]) -> tuple[str, int]:
    """Tầng 3 (Cứu hộ an toàn): Tự động trích xuất thực thể/đáp án từ OCR và ASR khi toàn bộ Gemini API bị quá tải hoặc từ chối."""
    if not context_items:
        return "Kết quả từ video", 0

    # 1. Tìm các cụm từ OCR có ý nghĩa nhất trong các ứng viên
    for idx, item in enumerate(context_items):
        doc = item.get("doc", {})
        ocr_text = (doc.get("ocr_text") or "").strip()
        asr_text = (doc.get("asr_text") or "").strip()

        if ocr_text and len(ocr_text) >= 3:
            clean_words = [w for w in ocr_text.split() if len(w) > 1]
            if clean_words:
                ans_candidate = " ".join(clean_words[:5])
                return ans_candidate, idx

        if asr_text and len(asr_text) >= 3:
            sentences = [s.strip() for s in re.split(r'[.,!?]', asr_text) if len(s.strip()) >= 3]
            if sentences:
                return sentences[0][:60], idx

    # Fallback cuối cùng
    first_doc = context_items[0].get("doc", {})
    fallback_text = first_doc.get("ocr_text") or first_doc.get("asr_text") or first_doc.get("video_id") or "Kết quả từ video"
    return fallback_text, 0


class QAAnsweringService:
    """Động cơ Video QA Thích ứng Thông minh (Dynamic Adaptive QA Routing) kết hợp Thuật toán Reciprocal Rank Fusion (RRF)."""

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
        top_k: int = 50,
    ) -> dict[str, Any]:
        """Quy trình Video QA: Phân tích LLM tự nhiên -> Đa truy xuất song song -> Hợp nhất toán học RRF -> Suy luận đáp án."""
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

        # 1. Phân tích ngữ nghĩa tự nhiên bằng LLM (không hardcode từ khóa)
        parsed = parse_query_with_llm(clean_q)
        visual_vi = parsed.get("visual_description_vi") or clean_q
        ocr_kws = parsed.get("ocr_keywords") or []
        asr_kws = parsed.get("asr_keywords") or []

        # 2. Truy xuất đa luồng thích ứng
        candidate_docs = []

        if ocr_kws or asr_kws:
            def _fetch_asr():
                res = []
                for kw in asr_kws:
                    if kw and len(kw.strip()) >= 2:
                        docs = self.asr_service.search(asr_query=kw.strip(), video_id=video_id_filter, k=25)
                        res.extend(docs)
                return res

            def _fetch_ocr():
                res = []
                for kw in ocr_kws:
                    if kw and len(kw.strip()) >= 2:
                        docs = self.ocr_service.search(ocr_query=kw.strip(), video_id=video_id_filter, k=25)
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

            # Hợp nhất đa luồng công bằng qua thuật toán Reciprocal Rank Fusion (RRF)
            candidate_docs = reciprocal_rank_fusion(
                vector_results=vector_results,
                ocr_results=ocr_results,
                asr_results=asr_results,
                top_k=top_k,
                k_const=60
            )
        else:
            # Câu hỏi thuần thị giác (Visual-only QA)
            candidate_docs = self.hybrid_service.search(query1=visual_vi, video_id=video_id_filter, k=top_k, skip_llm=True)

        if not candidate_docs:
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

        # 3. Bổ sung siêu dữ liệu chi tiết
        all_indices = [int(doc.get("idx")) for doc in candidate_docs if doc.get("idx") is not None]
        payloads = self.qdrant_store.get_payload_by_indices(all_indices)
        payload_map = {int(p.get("idx")): p for p in payloads if p and p.get("idx") is not None}
        for d in candidate_docs:
            idx = d.get("idx")
            if idx is not None and int(idx) in payload_map:
                d.update(payload_map[int(idx)])

        # 4. Gom ngữ cảnh thực tế của các ứng viên hàng đầu
        context_items = []
        for i, d in enumerate(candidate_docs[:15], 1):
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

        # 5. Gemini LLM đọc ngữ cảnh và suy luận đáp án chính xác
        best_answer, best_evidence_idx = self._infer_answer_with_llm(clean_q, context_items, api_key)

        evidence_item = context_items[best_evidence_idx] if best_evidence_idx < len(context_items) else context_items[0]
        evidence_doc = evidence_item["doc"]

        best_video_id = evidence_doc.get("video_id") or evidence_doc.get("L", "")
        best_stamp_ms = int((evidence_doc.get("frame_stamp") or 0.0) * 1000)

        # Định dạng chuẩn nộp bài BTC: <video_id>, <frame_id>, "<Answer>"
        submit_code = f'{best_video_id}, {evidence_doc.get("frame_id", 0)}, "{best_answer}"'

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
            "answer": best_answer,
            "submission_code": submit_code,
        }

        # Gắn answer vào tất cả các candidate frames để UI và clipboard hiển thị đồng bộ
        for cand in candidate_docs:
            cand["answer"] = best_answer
            cand["submission_code"] = f'{cand.get("video_id", "")}, {cand.get("frame_id", 0)}, "{best_answer}"'

        return {
            "ok": True,
            "question": clean_q,
            "answer": best_answer,
            "evidence_frame": evidence_data,
            "submission_code": submit_code,
            "candidate_frames": candidate_docs[:top_k],
        }

    def _infer_answer_with_llm(self, question: str, context_items: list[dict], api_key: str) -> tuple[str, int]:
        """Sử dụng Gemini LLM đọc ngữ cảnh OCR/ASR để trả về đáp án ngắn gọn, đủ thông tin và đúng trọng tâm."""
        if not context_items:
            return "Chưa xác định", 0

        if api_key:
            context_str = "\n".join([f"[{item['index']}] {item['text']}" for item in context_items])

            prompt = f"""Bạn là trợ lý AI chuyên gia giải bài toán Video Question Answering (AIC 2026).
Dưới đây là các đoạn thông tin thực tế được trích xuất từ các khung hình và lời thoại video trong cơ sở dữ liệu:

NGỮ CẢNH TRÍCH XUẤT TỪ VIDEO:
{context_str}

CÂU HỎI CỦA NGƯỜI DÙNG: "{question}"

YÊU CẦU TRẢ LỜI:
1. Đọc kỹ ngữ cảnh trích xuất và tìm thông tin trả lời đúng nhất cho câu hỏi.
2. Trả về ĐÚNG 1 DÒNG DUY NHẤT theo định dạng: <ĐÁP_ÁN> | [Số_thứ_tự_đoạn]
3. Đáp án phải ngắn gọn, trả lời thẳng vào trọng tâm câu hỏi và đầy đủ thông tin (ví dụ: 'Xã Vĩnh Phương, tỉnh Khánh Hòa', 'Sơn Dũng', 'Áo sơ mi trắng', '3 người bị thương'). Tuyệt đối không viết đoạn văn giải thích hay đàm thoại dài dòng.
Ví dụ mẫu: Xã Vĩnh Phương, tỉnh Khánh Hòa | [1]"""

            raw_text = call_gemini_api(prompt, api_key)
            if raw_text:
                ans = ""
                evidence_idx = 0
                if "|" in raw_text:
                    parts = raw_text.split("|")
                    ans = parts[0].strip().strip('"').strip("'")
                    idx_match = re.search(r'\d+', parts[1])
                    evidence_idx = max(0, int(idx_match.group()) - 1) if idx_match else 0
                    if evidence_idx >= len(context_items):
                        evidence_idx = 0
                else:
                    ans = raw_text.strip().split("\n")[0].strip('"').strip("'")

                # Bộ lọc hậu xử lý: Nếu câu trả lời chứa câu từ chối/xin lỗi dài dòng của Chatbot
                rejection_keywords = ["rất tiếc", "không chứa", "không có dữ liệu", "bạn vui lòng", "không tìm thấy", "xin lỗi"]
                is_rejection = any(kw in ans.lower() for kw in rejection_keywords)

                if ans and not is_rejection:
                    return ans, evidence_idx

        # TẦNG 3: Cứu hộ dự phòng Heuristic Extractor
        return extract_smart_heuristic_answer(question, context_items)
