import os
import re
import logging
from typing import Optional, Any
from pymongo import MongoClient, ASCENDING

logger = logging.getLogger(__name__)


class MongoMetadataRepository:
    """Quản lý lưu trữ metadata và thực hiện Atlas Search / Fuzzy / Text Search trên MongoDB."""

    def __init__(self, uri: Optional[str] = None, db_name: Optional[str] = None):
        """Khởi tạo kết nối MongoDB và thiết lập database/collection."""
        from dotenv import load_dotenv
        load_dotenv()

        env_uri = os.getenv("MONGO_SEARCH_URI") or os.getenv("MONGODB_URI", "").strip()
        env_db = os.getenv("MONGO_SEARCH_DB") or os.getenv("MONGODB_DB", "").strip()

        self.uri = env_uri or uri or "mongodb://localhost:27017"
        self.db_name = env_db or db_name or "aic-2026"
        self.client: Optional[MongoClient] = None
        self.db = None
        self.collection = None        # OCR / Keyframes collection
        self.ocr_collection = None    # Alias for OCR collection
        self.asr_collection = None    # ASR speech segments collection
        self.traffic_collection = None  # Traffic detection/segmentation collection (N-collection, Batch 2)
        self._memory_store: dict[int, dict[str, Any]] = {}
        self._memory_asr_store: list[dict[str, Any]] = []
        self.connect()

    def connect(self):
        """Thiết lập kết nối tới MongoDB và tự động nhận diện các collection OCR & ASR."""
        try:
            try:
                import certifi
                self.client = MongoClient(
                    self.uri,
                    tlsCAFile=certifi.where(),
                    tlsAllowInvalidCertificates=True,
                    serverSelectionTimeoutMS=5000
                )
                self.client.admin.command('ping')
            except Exception:
                self.client = MongoClient(
                    self.uri,
                    tlsAllowInvalidCertificates=True,
                    serverSelectionTimeoutMS=5000
                )
                self.client.admin.command('ping')

            self.db = self.client[self.db_name]
            existing_cols = self.db.list_collection_names()

            # 1. Phát hiện Collection OCR / Keyframes (ưu tiên: ocr_metadata -> ocr -> frames)
            if "ocr_metadata" in existing_cols:
                self.collection = self.db["ocr_metadata"]
            elif "ocr" in existing_cols:
                self.collection = self.db["ocr"]
            else:
                self.collection = self.db["frames"]
            self.ocr_collection = self.collection

            # 2. Phát hiện Collection ASR (ưu tiên: asr_metadata -> asr)
            if "asr_metadata" in existing_cols:
                self.asr_collection = self.db["asr_metadata"]
            elif "asr" in existing_cols:
                self.asr_collection = self.db["asr"]
            else:
                self.asr_collection = self.db["asr"]

            # Tạo index tối ưu
            try:
                self.collection.create_index([("idx", ASCENDING)], unique=True)
                self.collection.create_index([("video_id", ASCENDING), ("frame_id", ASCENDING)])
            except Exception as idx_err:
                logger.debug("Create index on OCR collection: %s", idx_err)

            try:
                self.asr_collection.create_index([("video_id", ASCENDING), ("frame_start", ASCENDING), ("frame_end", ASCENDING)])
            except Exception as asr_idx_err:
                logger.debug("Create index on ASR collection: %s", asr_idx_err)

            # 3. Traffic detection/segmentation collection (N-collection, Batch 2) - xem
            # scripts/ingest_traffic_detections.py. Unique theo (video_id, frame_id) vì mỗi frame
            # chỉ có đúng 1 dòng detection/segmentation.
            self.traffic_collection = self.db["traffic_detections"]
            try:
                self.traffic_collection.create_index(
                    [("video_id", ASCENDING), ("frame_id", ASCENDING)], unique=True
                )
            except Exception as traffic_idx_err:
                logger.debug("Create index on traffic_detections collection: %s", traffic_idx_err)

            logger.info(
                "Successfully connected to MongoDB at %s (OCR: '%s', ASR: '%s')",
                self.uri, self.collection.name, self.asr_collection.name
            )
        except Exception as e:
            logger.warning("Could not connect to MongoDB (%s). Using fallback in-memory store.", e)
            self.client = None
            self.collection = None
            self.ocr_collection = None
            self.asr_collection = None
            self.traffic_collection = None
            cache_file = os.path.join("data", "local_cache", "frames.json")
            if os.path.exists(cache_file):
                try:
                    import json
                    with open(cache_file, "r", encoding="utf-8") as f:
                        cached_docs = json.load(f)
                    for doc in cached_docs:
                        idx = doc.get("idx")
                        if idx is not None:
                            self._memory_store[idx] = doc
                    logger.info("Loaded %d cached frames into in-memory store from %s", len(self._memory_store), cache_file)
                except Exception as cache_err:
                    logger.warning("Could not load local frames cache (%s)", cache_err)

    # ---------------------------------------------------------------------------
    # 1. CORE OCR SEARCH (Atlas Search $search + Single Roundtrip Projection)
    # ---------------------------------------------------------------------------
    def search_ocr(
        self,
        query: str,
        limit: int = 100,
        max_edits: Optional[int] = 1,
        prefix_length: int = 1,
        video_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        Tìm kiếm mờ toàn văn (Fuzzy Full-text Search) trên trường ocr_text.
        Trả về trực tiếp danh sách keyframe documents đầy đủ trường trong 1 lượt gọi duy nhất.
        """
        if not query or not str(query).strip():
            return []

        clean_query = str(query).strip()

        # 1. Thử Atlas Search ($search) trên index ocr_search
        if self.collection is not None:
            try:
                search_text: dict[str, Any] = {
                    "query": clean_query,
                    "path": "ocr_text",
                }
                if max_edits is not None and max_edits > 0:
                    search_text["fuzzy"] = {
                        "maxEdits": max_edits,
                        "prefixLength": prefix_length,
                    }

                pipeline: list[dict[str, Any]] = [
                    {"$search": {"index": "ocr_search", "text": search_text}}
                ]
                if video_id:
                    pipeline.append({"$match": {"$or": [{"video_id": str(video_id)}, {"L": str(video_id)}]}})

                pipeline.extend([
                    {"$limit": limit},
                    {"$project": {
                        "_id": 0,
                        "idx": 1,
                        "video_id": 1,
                        "frame_id": 1,
                        "path": 1,
                        "video_url": 1,
                        "ocr_text": 1,
                        "fps": 1,
                        "frame_stamp": 1,
                        "objects": 1,
                        "detection": 1,
                        "score": {"$meta": "searchScore"},
                    }}
                ])
                results = list(self.collection.aggregate(pipeline))
                if results:
                    return results
            except Exception as e:
                logger.debug("Atlas Search on ocr_search unavailable (%s). Falling back to Regex.", e)

            # 2. Fallback sang Regex đơn kỳ (Single Projection Query)
            try:
                tokens = [w.strip() for w in re.split(r'[,;]+', clean_query) if w.strip()]
                pattern = "|".join(re.escape(t) for t in tokens) if tokens else re.escape(clean_query)
                filter_query: dict[str, Any] = {
                    "$or": [
                        {"ocr_text": {"$regex": pattern, "$options": "i"}},
                        {"text": {"$regex": pattern, "$options": "i"}},
                        {"text_description": {"$regex": pattern, "$options": "i"}},
                    ]
                }
                if video_id:
                    filter_query = {
                        "$and": [
                            {"$or": [{"video_id": str(video_id)}, {"L": str(video_id)}]},
                            filter_query
                        ]
                    }

                cursor = self.collection.find(filter_query, {"_id": 0}).limit(limit)
                res_list = list(cursor)
                for i, d in enumerate(res_list):
                    if "score" not in d:
                        d["score"] = round(float(max(0.2, 1.0 - (i * 0.01))), 4)
                return res_list
            except Exception as regex_err:
                logger.error("OCR Regex search failed: %s", regex_err)
                return []

        # 3. Fallback bộ nhớ (In-Memory)
        results = []
        pattern = re.escape(clean_query)
        for doc in self._memory_store.values():
            if video_id and str(doc.get("video_id") or doc.get("L")) != str(video_id):
                continue
            text_val = f"{doc.get('ocr_text', '')} {doc.get('text', '')}"
            if re.search(pattern, text_val, re.IGNORECASE):
                results.append(doc)
                if len(results) >= limit:
                    break
        return results

    # ---------------------------------------------------------------------------
    # 2. CORE ASR SEARCH (Atlas Search $search + Keyframe Span Mapping)
    # ---------------------------------------------------------------------------
    def search_asr(
        self,
        query: str,
        limit: int = 100,
        max_edits: Optional[int] = 1,
        prefix_length: int = 1,
        video_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        Tìm kiếm mờ (Fuzzy Search) trên trường text của asr_metadata,
        sau đó ánh xạ trực tiếp sang các keyframe documents nằm trong khoảng [frame_start, frame_end].
        """
        if not query or not str(query).strip():
            return []

        clean_query = str(query).strip()
        tokens = [w.strip() for w in re.split(r'[\s,.;:!?\-+]+', clean_query) if len(w.strip()) >= 2]
        if not tokens:
            tokens = [clean_query]

        asr_col = self.asr_collection if self.asr_collection is not None else (self.db["asr"] if self.db is not None else None)
        target_ocr_col = self.collection if self.collection is not None else (self.db["ocr"] if self.db is not None else None)

        if asr_col is not None and target_ocr_col is not None:
            asr_docs: list[dict[str, Any]] = []

            # 1. Thử Atlas Search ($search) trên index asr_search
            try:
                search_text: dict[str, Any] = {
                    "query": clean_query,
                    "path": "text",
                }
                if max_edits is not None and max_edits > 0:
                    search_text["fuzzy"] = {
                        "maxEdits": max_edits,
                        "prefixLength": prefix_length,
                    }

                asr_pipeline: list[dict[str, Any]] = [
                    {"$search": {"index": "asr_search", "text": search_text}}
                ]
                if video_id:
                    asr_pipeline.append({"$match": {"video_id": str(video_id)}})
                asr_pipeline.extend([
                    {"$limit": 50},
                    {"$project": {
                        "_id": 0,
                        "video_id": 1,
                        "frame_start": 1,
                        "frame_end": 1,
                        "t_start": 1,
                        "t_end": 1,
                        "text": 1,
                        "score": {"$meta": "searchScore"},
                    }}
                ])
                asr_docs = list(asr_col.aggregate(asr_pipeline))
            except Exception as e:
                logger.debug("Atlas Search on asr_search unavailable (%s). Falling back to Regex.", e)

            # 2. Fallback sang Regex Search trên ASR
            if not asr_docs:
                try:
                    token_conds = [{"text": {"$regex": re.escape(t), "$options": "i"}} for t in tokens[:8]]
                    filter_q: dict[str, Any] = {}
                    if video_id:
                        filter_q["video_id"] = str(video_id)

                    if len(tokens) > 1:
                        asr_q = {"$and": [filter_q, {"$or": token_conds}]} if filter_q else {"$or": token_conds}
                    else:
                        asr_q = {"$and": [filter_q, token_conds[0]]} if filter_q else token_conds[0]

                    cursor = asr_col.find(
                        asr_q,
                        {"_id": 0, "video_id": 1, "frame_start": 1, "frame_end": 1, "t_start": 1, "t_end": 1, "text": 1}
                    ).limit(50)
                    asr_docs = list(cursor)

                    def score_asr_doc(doc: dict[str, Any]) -> float:
                        doc_text = str(doc.get("text", "")).lower()
                        if clean_query.lower() in doc_text:
                            return 10.0 + len(clean_query)
                        return sum(1.0 for t in tokens if t.lower() in doc_text)

                    asr_docs.sort(key=score_asr_doc, reverse=True)
                except Exception as asr_err:
                    logger.error("ASR search query failed: %s", asr_err)
                    return []

            if not asr_docs:
                return []

            # 3. Ánh xạ các khoảng ASR sang keyframes trong 1 câu truy vấn gộp duy nhất
            frame_conditions = []
            seen_spans = set()
            asr_text_map: dict[tuple[str, int, int], str] = {}

            for doc in asr_docs[:30]:
                v_id = str(doc.get("video_id", "")).strip()
                f_start = doc.get("frame_start", 0)
                f_end = doc.get("frame_end", 0)
                if not f_start and not f_end and "t_start" in doc:
                    f_start = int(doc.get("t_start", 0) * 25)
                    f_end = int(doc.get("t_end", 0) * 25)

                if v_id and (v_id, f_start, f_end) not in seen_spans:
                    seen_spans.add((v_id, f_start, f_end))
                    frame_conditions.append({
                        "$or": [{"video_id": v_id}, {"L": v_id}],
                        "frame_id": {"$gte": max(0, f_start - 25), "$lte": f_end + 25}
                    })
                    asr_text_map[(v_id, f_start, f_end)] = doc.get("text", "")

            if not frame_conditions:
                return []

            try:
                cursor = target_ocr_col.find(
                    {"$or": frame_conditions},
                    {"_id": 0}
                ).limit(limit)
                keyframe_docs = list(cursor)

                matched_vids = {str(kf.get("video_id") or kf.get("L") or "").strip() for kf in keyframe_docs}
                for (span_vid, span_start, span_end), text_val in asr_text_map.items():
                    if span_vid not in matched_vids:
                        # Fallback: nếu không có frame trong cửa sổ hẹp, tìm frame gần nhất của video trong bảng
                        near_frame = target_ocr_col.find_one(
                            {
                                "$or": [{"video_id": span_vid}, {"L": span_vid}],
                                "frame_id": {"$gte": max(0, span_start - 300), "$lte": span_end + 300}
                            },
                            {"_id": 0}
                        )
                        if not near_frame:
                            near_frame = target_ocr_col.find_one(
                                {"$or": [{"video_id": span_vid}, {"L": span_vid}]},
                                {"_id": 0}
                            )
                        if near_frame and "idx" in near_frame:
                            fallback_doc = dict(near_frame)
                            fallback_doc["asr_text"] = text_val
                            fallback_doc["score"] = 0.90
                            keyframe_docs.append(fallback_doc)
                            matched_vids.add(span_vid)

                # 4. Chỉ giữ lại duy nhất 1 frame đầu tiên (frame sớm nhất) cho mỗi đoạn ASR span
                span_frames: dict[tuple[str, int, int], list[dict[str, Any]]] = {k: [] for k in asr_text_map}
                for kf in keyframe_docs:
                    v_id = str(kf.get("video_id") or kf.get("L") or "").strip()
                    f_id = int(kf.get("frame_id") or kf.get("idx") or 0)
                    for (span_vid, span_start, span_end), text_val in asr_text_map.items():
                        if span_vid == v_id and (span_start - 50 <= f_id <= span_end + 50):
                            kf["asr_text"] = text_val
                            if "score" not in kf:
                                kf["score"] = 0.95
                            span_frames[(span_vid, span_start, span_end)].append(kf)
                            break

                final_asr_keyframes = []
                seen_indices = set()
                for span_key in asr_text_map:
                    matched_list = span_frames.get(span_key, [])
                    if matched_list:
                        # Sắp xếp lấy duy nhất 1 frame đầu tiên (frame_id nhỏ nhất) của phân đoạn ASR này
                        matched_list.sort(key=lambda x: int(x.get("frame_id") or x.get("idx") or 0))
                        first_kf = matched_list[0]
                        kf_idx = first_kf.get("idx")
                        if kf_idx is None or kf_idx not in seen_indices:
                            if kf_idx is not None:
                                seen_indices.add(kf_idx)
                            final_asr_keyframes.append(first_kf)

                return final_asr_keyframes[:limit]
            except Exception as kf_err:
                logger.error("Mapping ASR to keyframes failed: %s", kf_err)
                return []

        # 4. Fallback bộ nhớ (In-Memory)
        return []

    # ---------------------------------------------------------------------------
    # 3. VIDEO-SCOPED HELPERS (Dùng cho bài toán TRAKE & Filter video_id)
    # ---------------------------------------------------------------------------
    def ocr_frame_ids_in_video(self, query: str, video_id: str, limit: int = 50) -> list[tuple[int, str]]:
        """Lấy danh sách (frame_id, path) khớp chữ OCR trong một video cụ thể."""
        if not query or not video_id:
            return []
        docs = self.search_ocr(query=query, limit=limit, video_id=video_id)
        results = []
        for d in docs:
            f_id = d.get("frame_id")
            path = d.get("path", "")
            if f_id is not None:
                results.append((int(f_id), str(path)))
        return results

    def asr_ranges_in_video(self, query: str, video_id: str, limit: int = 50) -> list[tuple[int, int]]:
        """Lấy danh sách các dải frame (frame_start, frame_end) khớp lời thoại trong một video cụ thể."""
        if not query or not video_id:
            return []
        asr_col = self.asr_collection if self.asr_collection is not None else (self.db["asr"] if self.db is not None else None)
        if asr_col is None:
            return []

        clean_query = str(query).strip()
        ranges: list[tuple[int, int]] = []

        try:
            # 1. Thử Atlas Search
            try:
                pipeline = [
                    {"$search": {"index": "asr_search", "text": {"query": clean_query, "path": "text", "fuzzy": {"maxEdits": 1}}}},
                    {"$match": {"video_id": str(video_id)}},
                    {"$limit": limit},
                    {"$project": {"_id": 0, "frame_start": 1, "frame_end": 1, "t_start": 1, "t_end": 1}}
                ]
                docs = list(asr_col.aggregate(pipeline))
                for d in docs:
                    f_start = d.get("frame_start") or int(d.get("t_start", 0) * 25)
                    f_end = d.get("frame_end") or int(d.get("t_end", 0) * 25)
                    ranges.append((int(f_start), int(f_end)))
                if ranges:
                    return ranges
            except Exception:
                pass

            # 2. Regex fallback
            cursor = asr_col.find(
                {"video_id": str(video_id), "text": {"$regex": re.escape(clean_query), "$options": "i"}},
                {"_id": 0, "frame_start": 1, "frame_end": 1, "t_start": 1, "t_end": 1}
            ).limit(limit)
            for d in cursor:
                f_start = d.get("frame_start") or int(d.get("t_start", 0) * 25)
                f_end = d.get("frame_end") or int(d.get("t_end", 0) * 25)
                ranges.append((int(f_start), int(f_end)))
            return ranges
        except Exception as e:
            logger.error("asr_ranges_in_video failed: %s", e)
            return []

    def keyframes_in_range(self, video_id: str, frame_start: int, frame_end: int, limit: int = 50) -> list[tuple[int, str]]:
        """Lấy danh sách (frame_id, path) các keyframe nằm trong một khoảng frame [frame_start, frame_end]."""
        if not video_id or self.collection is None:
            return []
        try:
            cursor = self.collection.find(
                {
                    "$or": [{"video_id": str(video_id)}, {"L": str(video_id)}],
                    "frame_id": {"$gte": frame_start, "$lte": frame_end}
                },
                {"_id": 0, "frame_id": 1, "path": 1}
            ).sort("frame_id", ASCENDING).limit(limit)
            return [(int(d["frame_id"]), str(d.get("path", ""))) for d in cursor if "frame_id" in d]
        except Exception as e:
            logger.error("keyframes_in_range failed: %s", e)
            return []

    # ---------------------------------------------------------------------------
    # 3b. TRAFFIC DETECTION/SEGMENTATION (N-collection, Batch 2) - đọc read-only,
    #     dữ liệu được ghi bởi scripts/ingest_traffic_detections.py.
    # ---------------------------------------------------------------------------
    def get_traffic_detail(self, video_id: str, frame_id: int) -> Optional[dict[str, Any]]:
        """Lấy đầy đủ 1 dòng detection/segmentation (kể cả mảng 'detections' bbox) của 1 frame -
        dùng cho modal xem chi tiết bounding box trên frontend."""
        if self.traffic_collection is None:
            return None
        try:
            return self.traffic_collection.find_one(
                {"video_id": str(video_id), "frame_id": int(frame_id)}, {"_id": 0}
            )
        except Exception as e:
            logger.error("get_traffic_detail failed for %s/%s: %s", video_id, frame_id, e)
            return None

    def get_traffic_stats(self, video_id: str) -> list[dict[str, Any]]:
        """Lấy chuỗi thời gian (time series) các chỉ số traffic của 1 video, sắp theo frame_id
        tăng dần - dùng cho biểu đồ mật độ phương tiện theo thời gian trên frontend. Chỉ trả về
        phần tóm tắt nhẹ (không kèm 'detections' đầy đủ) để payload gọn cho cả video dài."""
        if self.traffic_collection is None or not video_id:
            return []
        try:
            cursor = self.traffic_collection.find(
                {"video_id": str(video_id)},
                {
                    "_id": 0, "video_id": 1, "frame_id": 1, "timestamp_s": 1,
                    "vehicle_count": 1, "seg_vehicle_ratio": 1, "seg_road": 1,
                    "traffic_density_proxy": 1,
                    "det_car_count": 1, "det_person_count": 1, "det_motorcycle_count": 1,
                    "det_bus_count": 1, "det_truck_count": 1, "det_bicycle_count": 1,
                },
            ).sort("frame_id", ASCENDING)
            return list(cursor)
        except Exception as e:
            logger.error("get_traffic_stats failed for %s: %s", video_id, e)
            return []

    def list_traffic_video_ids(self) -> list[str]:
        """Danh sách các video_id riêng biệt hiện có dữ liệu traffic detection/segmentation
        (chính là tập 298 video N-collection sau khi nạp đầy đủ) - dùng cho bộ chọn video ở tab
        Traffic Analytics trên frontend."""
        if self.traffic_collection is None:
            return []
        try:
            return sorted([str(v) for v in self.traffic_collection.distinct("video_id") if v])
        except Exception as e:
            logger.error("list_traffic_video_ids failed: %s", e)
            return []

    # ---------------------------------------------------------------------------
    # 4. BACKWARD-COMPATIBLE CRUD & GENERAL FUZZY SEARCH
    # ---------------------------------------------------------------------------
    def upsert_frame(self, doc: dict[str, Any]) -> bool:
        """Thêm mới hoặc cập nhật thông tin metadata của một keyframe."""
        idx = doc.get("idx")
        if idx is None:
            return False

        if self.collection is not None:
            try:
                self.collection.update_one({"idx": idx}, {"$set": doc}, upsert=True)
                return True
            except Exception as e:
                logger.error("Failed to upsert frame idx %s in MongoDB: %s", idx, e)
                return False
        else:
            self._memory_store[idx] = doc
            return True

    def get_by_idx(self, idx: int) -> Optional[dict[str, Any]]:
        """Lấy thông tin chi tiết metadata của một keyframe theo chỉ số idx."""
        if self.collection is not None:
            return self.collection.find_one({"idx": idx}, {"_id": 0})
        return self._memory_store.get(idx)

    def get_by_indices(self, idx_list: list[int]) -> list[dict[str, Any]]:
        """Lấy danh sách các documents metadata theo danh sách idx và bảo toàn thứ tự ban đầu."""
        if not idx_list:
            return []

        if self.collection is not None:
            try:
                cursor = self.collection.find({"idx": {"$in": idx_list}}, {"_id": 0})
                doc_map = {doc["idx"]: doc for doc in cursor}
                return [doc_map[idx] for idx in idx_list if idx in doc_map]
            except Exception as e:
                logger.error("get_by_indices failed: %s", e)
                return []
        else:
            return [self._memory_store[idx] for idx in idx_list if idx in self._memory_store]

    def get_by_video_id(self, video_id: str) -> list[dict[str, Any]]:
        """Lấy toàn bộ danh sách keyframe của một video_id theo thứ tự thời gian tăng dần."""
        if not video_id:
            return []
        if self.collection is not None:
            try:
                cursor = self.collection.find(
                    {"$or": [{"video_id": video_id}, {"L": video_id}]},
                    {"_id": 0}
                ).sort("frame_id", ASCENDING)
                return list(cursor)
            except Exception as e:
                logger.error("get_by_video_id failed: %s", e)
                return []
        else:
            frames = [doc for doc in self._memory_store.values() if str(doc.get("video_id") or doc.get("L")) == str(video_id)]
            frames.sort(key=lambda d: d.get("frame_id", 0))
            return frames

    def list_video_ids(self) -> list[str]:
        """Lấy danh sách toàn bộ các video_id riêng biệt có trong cơ sở dữ liệu."""
        if self.collection is not None:
            try:
                video_ids = self.collection.distinct("video_id")
                if not video_ids:
                    video_ids = self.collection.distinct("L")
                return sorted([str(v) for v in video_ids if v])
            except Exception as e:
                logger.error("list_video_ids failed: %s", e)
                return []
        else:
            v_ids = set()
            for doc in self._memory_store.values():
                v = doc.get("video_id") or doc.get("L")
                if v:
                    v_ids.add(str(v))
            return sorted(list(v_ids))

    def fuzzy_search(
        self,
        detection: Optional[list[str]] = None,
        objects: Optional[list[str]] = None,
        operator: str = "AND",
        text: Optional[str] = None,
        asr_text: Optional[str] = None,
        video_id: Optional[str] = None,
        k: int = 100,
    ) -> list[int]:
        """Tìm kiếm mờ (Fuzzy / Text Search) trên metadata OCR, ASR, Objects và Detection trả về mảng idx."""
        matched_indices: list[int] = []

        # 1. Tìm ASR
        if asr_text:
            asr_results = self.search_asr(query=asr_text, limit=k, video_id=video_id)
            matched_indices.extend([doc["idx"] for doc in asr_results if "idx" in doc])
            if not text and not objects and not detection:
                return list(dict.fromkeys(matched_indices))[:k]

        # 2. Tìm OCR Text
        if text:
            ocr_results = self.search_ocr(query=text, limit=k, video_id=video_id)
            matched_indices.extend([doc["idx"] for doc in ocr_results if "idx" in doc])

        # 3. Tìm Objects / Detection (nếu có)
        if (objects or detection) and self.collection is not None:
            try:
                conds = []
                if video_id:
                    conds.append({"$or": [{"video_id": str(video_id)}, {"L": str(video_id)}]})
                if objects:
                    obj_conds = [{"objects": {"$regex": re.escape(o), "$options": "i"}} for o in objects]
                    conds.append({"$and": obj_conds} if operator == "AND" else {"$or": obj_conds})
                if detection:
                    det_conds = [{"detection": {"$regex": re.escape(d), "$options": "i"}} for d in detection]
                    conds.append({"$and": det_conds} if operator == "AND" else {"$or": det_conds})
                
                query_obj = {"$and": conds} if len(conds) > 1 else (conds[0] if conds else {})
                cursor = self.collection.find(query_obj, {"_id": 0, "idx": 1}).limit(k)
                matched_indices.extend([d["idx"] for d in cursor if "idx" in d])
            except Exception as e:
                logger.error("Objects/detection search failed: %s", e)

        # Fallback in-memory
        if not matched_indices and not self.collection:
            for idx, doc in self._memory_store.items():
                if self._match_in_memory(doc, detection, objects, operator, text, asr_text, video_id):
                    matched_indices.append(idx)
                    if len(matched_indices) >= k:
                        break

        return list(dict.fromkeys(matched_indices))[:k]

    def _match_in_memory(self, doc, detection, objects, operator, text, asr_text, video_id):
        """Khớp dữ liệu bộ nhớ cục bộ khi không có kết nối cơ sở dữ liệu."""
        if video_id and str(doc.get("video_id") or doc.get("L")) != str(video_id):
            return False

        if objects:
            doc_objs = str(doc.get("objects", ""))
            matches = [bool(re.search(re.escape(o), doc_objs, re.IGNORECASE)) for o in objects]
            if operator == "AND" and not all(matches):
                return False
            if operator == "OR" and not any(matches):
                return False

        if text:
            pattern = re.escape(text)
            t_combined = f"{doc.get('ocr_text', '')} {doc.get('text', '')} {doc.get('text_description', '')}"
            if not re.search(pattern, t_combined, re.IGNORECASE):
                return False

        if asr_text:
            if not re.search(re.escape(asr_text), str(doc.get("asr_text", "")), re.IGNORECASE):
                return False

        return True
