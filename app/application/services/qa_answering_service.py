import logging
from typing import Optional, Any

from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.application.services.ocr_search_service import OCRSearchService
from app.application.services.asr_search_service import ASRSearchService
from app.application.services.hybrid_search_service import HybridSearchService
from app.domain.constants import DEFAULT_FPS

logger = logging.getLogger(__name__)

# Tuning values for attaching ASR context to evidence frames (behaviour-neutral names).
ASR_CONTEXT_SECONDS = 15.0     # window around a frame in which ASR segments count as context
FRAME_SEGMENT_TOLERANCE = 12   # frames of slack when testing frame-in-segment via frame ranges
SEGMENT_EDGE_SECONDS = 0.5     # seconds of slack when testing frame-in-segment via timestamps
MAX_ASR_SEGMENTS = 500         # cap on ASR segments fetched per query
MAX_ASR_SNIPPETS = 6           # max ASR snippets joined into one frame's asr_text
MIN_ASR_TEXT_LEN = 10          # shorter asr_text is treated as missing and refilled
SEGMENT_KEY_TEXT_LEN = 60      # asr_text prefix used as the grouping key fallback


class QAAnsweringService:
    """
    Động cơ Truy xuất Khung hình Bằng chứng QA Thuần Embedding & Đa phương thức (Evidence Frame Retrieval Engine).
    Hoàn toàn không phụ thuộc LLM - Trả về đầy đủ Top-K theo người dùng chọn.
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

    @staticmethod
    def _clean_question_for_visual(question: str) -> str:
        """
        Làm sạch câu hỏi tự nhiên thành câu mô tả thị giác tối ưu cho mô hình Embedding VLM (Jina):
        - Nếu câu query gồm nhiều câu (mô tả bối cảnh + câu hỏi kết thúc bằng '?'):
          Tự động tách câu hỏi ra, lấy câu mô tả bối cảnh làm gốc thị giác và gộp với thực thể cần tìm.
        - Loại bỏ các từ nghi vấn ('có bao nhiêu', 'ở đâu', 'như thế nào'...), mệnh lệnh ('hãy cho biết'...).
        """
        import re
        if not question or not question.strip():
            return ""
        raw = question.strip()

        # Tách các câu ngăn cách bởi dấu chấm câu hoặc xuống dòng
        sentence_parts = [s.strip() for s in re.split(r'(?<=[.!?\n])\s+', raw) if s.strip()]

        question_indicator_re = re.compile(
            r'(\?|\b(?:có\s+bao\s+nhiêu|bao\s+nhiêu|mấy|ai|ở\s+đâu|nơi\s+nào|khi\s+nào|lúc\s+nào|mấy\s+giờ|như\s+thế\s+nào|thế\s+nào|màu\s+gì|loại\s+gì|chiếc\s+gì|con\s+gì|làm\s+gì|đang\s+làm\s+gì|nghề\s+gì|của\s+ai|có\s+phải|phải\s+không|là\s+gì|tên\s+gì|tên\s+là\s+gì|how\s+many|how\s+much|what|where|when|why|who)\b)',
            re.IGNORECASE
        )

        visual_sentences = []
        question_sentences = []

        for s in sentence_parts:
            if s.endswith('?') or question_indicator_re.search(s):
                question_sentences.append(s)
            else:
                visual_sentences.append(s)

        # Trường hợp 1: Có câu mô tả bối cảnh riêng và câu hỏi riêng (rất phổ biến trong đề thi AIC)
        if visual_sentences:
            desc_text = " ".join(visual_sentences).strip()
            desc_text = re.sub(r'^(hãy\s+cho\s+biết|cho\s+biết|hãy\s+tìm|tìm\s+xem|tìm\s+kiếm|trong\s+video|trong\s+clip)\s+', '', desc_text, flags=re.IGNORECASE)

            cleaned_questions = []
            for qs in question_sentences:
                cleaned_q = re.sub(r'[\?!.,:;"\']+$', '', qs).strip()
                cleaned_q = re.sub(r'\b(không\s+tính\s+[^,]+,\s*)', '', cleaned_q, flags=re.IGNORECASE)
                cleaned_q = re.sub(r'\b(có\s+bao\s+nhiêu|bao\s+nhiêu|mấy|ở\s+đâu|ai|khi\s+nào|như\s+thế\s+nào|là\s+gì)\b', '', cleaned_q, flags=re.IGNORECASE)
                cleaned_q = re.sub(r'\s+', ' ', cleaned_q).strip()
                if len(cleaned_q) >= 3 and cleaned_q.lower() not in desc_text.lower():
                    cleaned_questions.append(cleaned_q)

            res = f"{desc_text} {' '.join(cleaned_questions)}" if cleaned_questions else desc_text
            return res.strip()

        # Trường hợp 2: Toàn bộ câu là 1 câu hỏi duy nhất (lọc các từ nghi vấn trong câu)
        q = raw
        q = re.sub(r'[\?!.,:;"\']+$', '', q).strip()
        patterns = [
            r'^(hãy\s+cho\s+biết|cho\s+biết|hãy\s+tìm|tìm\s+xem|tìm\s+kiếm|hỏi|trong\s+video|trong\s+clip|đoạn\s+clip|phân\s+cảnh)\s+',
            r'^(ai\s+là|ai\s+đã|ai|người\s+nào\s+là)\s+',
            r'\b(có\s+bao\s+nhiêu|bao\s+nhiêu|mấy|ở\s+đâu|nơi\s+nào|lúc\s+nào|khi\s+nào|mấy\s+giờ|như\s+thế\s+nào|thế\s+nào|màu\s+gì|loại\s+gì|chiếc\s+gì|con\s+gì|làm\s+gì|đang\s+làm\s+gì|nghề\s+gì|của\s+ai|có\s+phải\s+không|phải\s+không|là\s+gì|tên\s+là\s+gì|tên\s+gì)\b',
            r'^(who\s+is|what\s+is|where\s+is|when\s+is|how\s+many|how\s+much|tell\s+me|show\s+me)\s+',
            r'\s+(what|where|when|why|who)$',
        ]
        for pat in patterns:
            q = re.sub(pat, ' ', q, flags=re.IGNORECASE).strip()
        q = re.sub(r'\s+', ' ', q).strip()
        return q if len(q) >= 2 else raw

    def answer_question(
        self,
        question: str,
        video_id_filter: Optional[str] = None,
        ocr_query: Optional[str] = None,
        asr_query: Optional[str] = None,
        model_name: str = "jina",
        top_k: int = 50,
        exclude_indices: Optional[set[int]] = None,
        cross_temporal_mode: str = "entity_routing",
        custom_resolution: Optional[dict[str, Any]] = None,
        skip_llm: bool = True,
        llm_provider: Optional[str] = None,
        llm_model: Optional[str] = None,
        llm_api_key: Optional[str] = None,
        llm_base_url: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Truy xuất Top-K khung hình ứng viên bằng chứng cho bài toán Video QA:
        - Tự động lọc từ nghi vấn để tạo câu mô tả thị giác sạch cho Jina.
        - Tìm kiếm kết hợp OCR và ASR do người dùng chỉ định.
        - Tự động nạp đầy đủ đoạn hội thoại ASR theo timestamp để người dùng quan sát và tự trả lời.
        """
        clean_q = question.strip() if question and question.strip() else ""
        clean_ocr = ocr_query.strip() if ocr_query and ocr_query.strip() else None
        clean_asr = asr_query.strip() if asr_query and asr_query.strip() else None

        if not clean_q and not clean_ocr and not clean_asr:
            return {
                "ok": False,
                "error": "Vui lòng nhập câu hỏi hoặc từ khóa OCR/ASR để tìm kiếm",
                "question": "",
                "evidence_frame": None,
                "candidate_frames": [],
                "results": [],
            }

        clean_visual = self._clean_question_for_visual(clean_q) if clean_q else None

        # 1. Truy xuất đa phương thức qua HybridSearchService với task_mode="qa"
        # Lấy dôi dư ứng viên để sau khi deduplicate các frame thuộc cùng đoạn ASR vẫn bảo đảm đủ top_k
        fetch_k = max(int(top_k) * 3, 100)
        candidate_docs = self.hybrid_service.search(
            query1=clean_visual or clean_q or None,
            text=clean_ocr,
            asr_text=clean_asr,
            video_id=video_id_filter,
            model_name=model_name,
            k=fetch_k,
            augment=False,
            skip_llm=skip_llm,
            exclude_indices=exclude_indices,
            task_mode="qa",
            cross_temporal_mode=cross_temporal_mode,
            custom_resolution=custom_resolution,
            llm_provider=llm_provider,
            llm_model=llm_model,
            llm_api_key=llm_api_key,
            llm_base_url=llm_base_url,
        )

        if not candidate_docs:
            return {
                "cross_temporal_resolution": self.hybrid_service.last_resolution,
                "ok": False,
                "error": "Không tìm thấy khung hình phù hợp trong cơ sở dữ liệu video",
                "question": clean_q,
                "evidence_frame": None,
                "candidate_frames": [],
                "results": [],
                "top_k": 0,
            }

        # 2. Bổ sung siêu dữ liệu chi tiết từ Qdrant Local Payload
        all_indices = [int(doc.get("idx")) for doc in candidate_docs if doc.get("idx") is not None]
        payloads = self.qdrant_store.get_payload_by_indices(all_indices)
        payload_map = {int(p.get("idx")): p for p in payloads if p and p.get("idx") is not None}
        for d in candidate_docs:
            idx = d.get("idx")
            if idx is not None and int(idx) in payload_map:
                d.update(payload_map[int(idx)])

        # 3. Tự động nạp Lời thoại ASR theo Timestamp & Xác định Phân đoạn ASR của từng khung hình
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
                    elif stamp is None and "frame_id" in d:
                        try:
                            stamp = float(d["frame_id"]) / float(DEFAULT_FPS)
                        except (ValueError, TypeError):
                            stamp = 0.0
                    elif stamp is None:
                        stamp = 0.0
                    d["_computed_stamp"] = float(stamp)

                    if v_id:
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
                            "t_start": {"$lte": max_s + ASR_CONTEXT_SECONDS},
                            "t_end": {"$gte": max(0.0, min_s - ASR_CONTEXT_SECONDS)},
                        }
                        for vid, (min_s, max_s) in video_ranges.items()
                    ]
                    asr_query_filter = {"$or": or_filters} if len(or_filters) > 1 else or_filters[0]
                    asr_cursor = asr_col.find(
                        asr_query_filter,
                        {"_id": 1, "video_id": 1, "t_start": 1, "t_end": 1, "frame_start": 1, "frame_end": 1, "text": 1}
                    )
                    if hasattr(asr_cursor, "limit"):
                        asr_cursor = asr_cursor.limit(MAX_ASR_SEGMENTS)

                    asr_by_video: dict[str, list[dict[str, Any]]] = {}
                    for seg in asr_cursor:
                        vid = seg.get("video_id")
                        if vid:
                            asr_by_video.setdefault(str(vid), []).append(seg)

                    for d in candidate_docs:
                        v_id = str(d.get("video_id") or d.get("L", "")).strip()
                        stamp = d.get("_computed_stamp", 0.0)
                        f_id = None
                        try:
                            if d.get("frame_id") is not None:
                                f_id = int(d["frame_id"])
                        except (ValueError, TypeError):
                            f_id = None

                        matching_texts: list[str] = []
                        matched_primary_seg = None

                        for seg in asr_by_video.get(v_id, []):
                            t_s = float(seg.get("t_start", 0.0))
                            t_e = float(seg.get("t_end", 0.0))
                            fs = seg.get("frame_start")
                            fe = seg.get("frame_end")

                            # Kiểm tra frame có rơi đúng vào phân đoạn ASR này không
                            in_seg = False
                            if fs is not None and fe is not None and f_id is not None:
                                in_seg = (int(fs) - FRAME_SEGMENT_TOLERANCE <= f_id <= int(fe) + FRAME_SEGMENT_TOLERANCE)
                            elif t_s - SEGMENT_EDGE_SECONDS <= stamp <= t_e + SEGMENT_EDGE_SECONDS:
                                in_seg = True

                            if in_seg and matched_primary_seg is None:
                                matched_primary_seg = seg

                            if t_s <= stamp + ASR_CONTEXT_SECONDS and t_e >= max(0.0, stamp - ASR_CONTEXT_SECONDS):
                                t = seg.get("text", "").strip()
                                if t and t not in matching_texts:
                                    matching_texts.append(t)

                        # Gán đoạn hội thoại xung quanh để hiển thị
                        if matching_texts and (not d.get("asr_text") or len(str(d.get("asr_text")).strip()) < MIN_ASR_TEXT_LEN):
                            d["asr_text"] = " ".join(matching_texts[:MAX_ASR_SNIPPETS])

                        # Gán định danh phân đoạn ASR để gom nhóm
                        if matched_primary_seg:
                            seg_id = str(matched_primary_seg.get("_id") or f"{round(float(matched_primary_seg.get('t_start', 0)), 1)}_{round(float(matched_primary_seg.get('t_end', 0)), 1)}")
                            d["_asr_segment_key"] = (v_id, seg_id)
                        elif d.get("asr_text") and len(str(d.get("asr_text")).strip()) >= MIN_ASR_TEXT_LEN:
                            # Fallback nếu frame đã có asr_text từ MongoDB search_asr
                            d["_asr_segment_key"] = (v_id, str(d.get("asr_text")).strip()[:SEGMENT_KEY_TEXT_LEN])
            except Exception as e:
                logger.debug("Enrich ASR context error: %s", e)

        # 4. Gom nhóm theo đoạn ASR: Nếu nhiều frame thuộc cùng 1 đoạn ASR thì chỉ giữ lại frame đầu tiên của đoạn đó
        grouped_by_asr: dict[Any, list[dict[str, Any]]] = {}
        ordered_items: list[tuple[str, Any]] = []

        for d in candidate_docs:
            asr_key = d.get("_asr_segment_key")
            if asr_key:
                if asr_key not in grouped_by_asr:
                    grouped_by_asr[asr_key] = []
                    ordered_items.append(("asr", asr_key))
                grouped_by_asr[asr_key].append(d)
            else:
                ordered_items.append(("frame", d))

        filtered_candidate_docs: list[dict[str, Any]] = []
        seen_indices = set()

        for item_type, val in ordered_items:
            if item_type == "frame":
                f_idx = val.get("idx")
                if f_idx is None or f_idx not in seen_indices:
                    if f_idx is not None:
                        seen_indices.add(f_idx)
                    filtered_candidate_docs.append(val)
            elif item_type == "asr":
                cluster = grouped_by_asr[val]
                # Chọn frame đầu tiên của phân đoạn ASR (frame sớm nhất: frame_id hoặc timestamp nhỏ nhất)
                def get_frame_sort_key(doc: dict[str, Any]) -> float:
                    try:
                        if doc.get("frame_id") is not None:
                            return float(doc["frame_id"])
                    except (ValueError, TypeError):
                        pass
                    return float(doc.get("_computed_stamp", 0.0))

                cluster.sort(key=get_frame_sort_key)
                first_frame = cluster[0]
                f_idx = first_frame.get("idx")
                if f_idx is None or f_idx not in seen_indices:
                    if f_idx is not None:
                        seen_indices.add(f_idx)
                    filtered_candidate_docs.append(first_frame)

        # Cắt về số lượng top_k yêu cầu
        candidate_docs = filtered_candidate_docs[:top_k]

        # Dọn dẹp các trường tạm
        for d in candidate_docs:
            d.pop("_computed_stamp", None)
            d.pop("_asr_segment_key", None)

        # 5. Gắn cấu trúc định dạng chuẩn BTC cho từng candidate frame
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
            "cross_temporal_resolution": self.hybrid_service.last_resolution,
            "results": candidate_docs,
            "top_k": len(candidate_docs),
        }
