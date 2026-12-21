import os
import re
import logging
from typing import Optional, Any
from pymongo import MongoClient, ASCENDING
from app.domain.lexical_matching import lexical_score, phrase_pattern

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

            asr_cache = os.path.join("data", "local_cache", "asr.json")
            if os.path.exists(asr_cache):
                try:
                    import json
                    with open(asr_cache, encoding="utf-8") as f:
                        self._memory_asr_store = json.load(f)
                except (OSError, ValueError) as exc:
                    logger.warning("Could not load ASR cache: %s", type(exc).__name__)

    # ---------------------------------------------------------------------------
    # 1. CORE OCR SEARCH (Atlas Search $search + Single Roundtrip Projection)
    # ---------------------------------------------------------------------------
    def _lexical_documents(self, collection, memory_docs, query, fields, limit, max_edits, video_id):
        """Rank full-phrase evidence consistently; unrelated token hits never consume top-k."""
        if not query or not str(query).strip() or limit <= 0:
            return []
        query = str(query).strip()
        max_edits = 1 if max_edits else 0

        def scored(docs):
            results = []
            for doc in docs:
                if video_id and str(doc.get("video_id") or doc.get("L")) != str(video_id):
                    continue
                score = max((lexical_score(query, doc.get(f, ""), max_edits) for f in fields), default=0)
                if score:
                    results.append({**doc, "score": score, "lexical_score": score})
            return sorted(results, key=lambda d: -d["lexical_score"])

        if collection is None:
            return scored(memory_docs)[:limit]
        # Atlas supplies fuzzy candidates. Validate the complete phrase after retrieval.
        # The local fallback below recovers exact matches even when Atlas token hits fill its pool.
        atlas_results = []
        try:
            search = {"query": query, "path": fields[0], "matchCriteria": "all"}
            if max_edits:
                search["fuzzy"] = {"maxEdits": 1, "prefixLength": 0}
            pipeline = [{"$search": {"index": "asr_search" if fields[0] == "text" else "ocr_search", "text": search}}]
            if video_id:
                pipeline.append({"$match": {"$or": [{"video_id": str(video_id)}, {"L": str(video_id)}]}})
            pipeline.extend([{"$limit": max(limit * 3, 100)}, {"$project": {"_id": 0}}])
            atlas_results = scored(collection.aggregate(pipeline))
        except Exception as exc:
            logger.debug("Atlas lexical search unavailable: %s", type(exc).__name__)

        if len(atlas_results) >= limit and atlas_results[limit - 1]["lexical_score"] == 1.0:
            return atlas_results[:limit]

        # Exact phrases first, fuzzy phrases second. Do not LIMIT a word-wise OR scan.
        candidates = []
        try:
            for edits in range(max_edits + 1):
                conditions = {"$or": [{field: {"$regex": phrase_pattern(query, edits), "$options": "i"}} for field in fields]}
                if video_id:
                    conditions = {"$and": [conditions, {"$or": [{"video_id": str(video_id)}, {"L": str(video_id)}]}]}
                candidates.extend(scored(collection.find(conditions, {"_id": 0}).limit(limit)))
                if len(candidates) >= limit:
                    break
        except Exception as exc:
            logger.warning("Local lexical search failed: %s", type(exc).__name__)
        unique = {}
        for doc in sorted(candidates + atlas_results, key=lambda d: -d["lexical_score"]):
            key = (doc.get("idx"), doc.get("video_id"), doc.get("frame_start"),
                   doc.get("frame_end"), doc.get("t_start"), doc.get("t_end"))
            unique.setdefault(key, doc)
        return list(unique.values())[:limit]

    def search_ocr(self, query: str, limit: int = 100, max_edits: Optional[int] = 1,
                   prefix_length: int = 1, video_id: Optional[str] = None) -> list[dict[str, Any]]:
        return self._lexical_documents(
            self.collection, self._memory_store.values(), query,
            ("ocr_text", "text"), limit, max_edits, video_id,
        )

    @staticmethod
    def _frame_in_span(frame, span):
        if str(frame.get("video_id") or frame.get("L")) != str(span.get("video_id")):
            return False
        if span.get("frame_start") is not None and span.get("frame_end") is not None:
            fid = frame.get("frame_id")
            return fid is not None and float(span["frame_start"]) <= float(fid) <= float(span["frame_end"])
        if span.get("t_start") is None or span.get("t_end") is None:
            return False
        timestamp = frame.get("frame_stamp")
        if timestamp is None and frame.get("fps") and frame.get("frame_id") is not None:
            timestamp = float(frame["frame_id"]) / float(frame["fps"])
        return timestamp is not None and float(span["t_start"]) <= float(timestamp) <= float(span["t_end"])

    def candidate_name_evidence(self, frames, terms, nearby_seconds=12.0):
        """Check retrieved scenes directly, avoiding global lexical top-k truncation.

        ASR outside the actual frame span is explicitly marked nearby and discounted.
        A place mentioned elsewhere in a long news video never labels the whole video.
        """
        if not frames or not terms:
            return {}
        frames = {f['idx']: dict(f) for f in frames if f.get('idx') is not None}
        for doc in self.get_by_indices(list(frames)):
            if doc.get('idx') in frames:
                for field in ('ocr_text', 'text', 'asr_text'):
                    if doc.get(field):
                        frames[doc['idx']][field] = doc[field]
        videos = {str(f.get('video_id') or f.get('L')) for f in frames.values()}
        spans_by_video = {}
        if self.asr_collection is not None:
            try:
                patterns = [phrase_pattern(name) for name, _ in terms]
                condition = {'video_id': {'$in': list(videos)},
                             'text': {'$regex': '|'.join(patterns), '$options': 'i'}}
                spans = list(self.asr_collection.find(condition, {'_id': 0}).limit(10000).max_time_ms(8000))
            except Exception as exc:
                logger.warning('Candidate ASR lookup failed: %s', type(exc).__name__)
                spans = []
        else:
            spans = self._memory_asr_store
        for span in spans:
            vid = str(span.get('video_id'))
            if vid in videos:
                spans_by_video.setdefault(vid, []).append(span)
        evidence = {}
        for idx, frame in frames.items():
            target = {}
            def consider(text, modality, scope='frame', distance=0.0, span=None):
                for name, confidence in terms:
                    match = lexical_score(name, text, 1)
                    weighted = confidence * match * (1 if scope == 'frame' else .65)
                    key = f'{modality}_evidence'
                    if weighted > target.get(key, {}).get('weighted_score', 0):
                        target[key] = dict(designation=name, confidence=confidence, match_score=match,
                                           weighted_score=weighted, scope=scope, distance_seconds=round(distance, 2))
                        target[f'{modality}_text'] = text
                        if span:
                            target['asr_span'] = {k: span[k] for k in ('video_id', 'frame_start', 'frame_end', 't_start', 't_end') if k in span}
            consider(frame.get('ocr_text') or frame.get('text') or '', 'ocr')
            consider(frame.get('asr_text') or '', 'asr')
            for span in spans_by_video.get(str(frame.get('video_id') or frame.get('L')), []):
                if self._frame_in_span(frame, span):
                    consider(span.get('text', ''), 'asr', span=span)
                    continue
                fps = frame.get('fps')
                timestamp = frame.get('frame_stamp')
                if timestamp is None and fps and frame.get('frame_id') is not None:
                    timestamp = frame['frame_id'] / fps
                start, end = span.get('t_start'), span.get('t_end')
                if (start is None or end is None) and fps and span.get('frame_start') is not None and span.get('frame_end') is not None:
                    start, end = span['frame_start'] / fps, span['frame_end'] / fps
                if timestamp is not None and start is not None and end is not None:
                    distance = max(float(start) - float(timestamp), float(timestamp) - float(end), 0)
                    if distance <= nearby_seconds:
                        consider(span.get('text', ''), 'asr', 'nearby', distance, span)
            if target:
                evidence[idx] = target
        return evidence

    def search_asr(self, query: str, limit: int = 100, max_edits: Optional[int] = 1,
                   prefix_length: int = 1, video_id: Optional[str] = None,
                   keyframe_provider=None) -> list[dict[str, Any]]:
        """Map each matched transcript to ALL indexed frames inside its actual span.

        keyframe_provider can supply Qdrant frames for videos missing from OCR.
        No first-frame/whole-video proxy and no guessed FPS are used.
        """
        if not query or not str(query).strip() or limit <= 0:
            return []
        spans = self._lexical_documents(
            self.asr_collection, self._memory_asr_store, query, ("text",),
            max(limit, 100), max_edits, video_id,
        )
        matches = {}
        for span in spans:
            vid = span.get("video_id")
            if not vid:
                continue
            if self.collection is not None:
                condition = {"$or": [{"video_id": str(vid)}, {"L": str(vid)}]}
                if span.get("frame_start") is not None and span.get("frame_end") is not None:
                    condition["frame_id"] = {"$gte": span["frame_start"], "$lte": span["frame_end"]}
                elif span.get("t_start") is not None and span.get("t_end") is not None:
                    condition["frame_stamp"] = {"$gte": span["t_start"], "$lte": span["t_end"]}
                else:
                    continue
                frames = list(self.collection.find(condition, {"_id": 0}).limit(limit))
            else:
                frames = [f for f in self._memory_store.values() if self._frame_in_span(f, span)]
            if keyframe_provider is not None:
                frames += keyframe_provider(span, limit)
            for frame in frames:
                idx = frame.get("idx")
                if idx is None or not self._frame_in_span(frame, span):
                    continue
                if idx not in matches or span["lexical_score"] > matches[idx]["lexical_score"]:
                    matches[idx] = {**frame, "asr_text": span.get("text", ""),
                                    "score": span["lexical_score"], "lexical_score": span["lexical_score"],
                                    "asr_span": {k: span[k] for k in ("video_id", "frame_start", "frame_end", "t_start", "t_end") if k in span}}
            # Spans are already sorted by lexical strength; subsequent weaker
            # matches cannot improve a full candidate pool.
            if len(matches) >= limit:
                break
        # Also support caches where ASR was already joined onto frames.
        if self.asr_collection is None:
            for frame in self._memory_store.values():
                if video_id and str(frame.get("video_id")) != str(video_id):
                    continue
                score = lexical_score(query, frame.get("asr_text", ""), 1 if max_edits else 0)
                if score and frame.get("idx") not in matches:
                    matches[frame["idx"]] = {**frame, "score": score, "lexical_score": score}
        return sorted(matches.values(), key=lambda d: (-d["lexical_score"], str(d.get("video_id", "")), d.get("frame_id", 0)))[:limit]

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
        if not matched_indices and self.collection is None:
            for idx, doc in self._memory_store.items():
                if self._match_in_memory(doc, detection, objects, operator, text, asr_text, video_id):
                    matched_indices.append(idx)
                    if len(matched_indices) >= k:
                        break

        return list(dict.fromkeys(matched_indices))[:k]

    def filter_metadata_indices(self, indices=None, *, objects=None, detection=None,
                                operator="AND", video_id=None, k=100):
        """Structured constraints, evaluated independently of ranked OCR/ASR lists."""
        if indices == []:
            return []
        if self.collection is not None:
            conditions = []
            if indices is not None:
                conditions.append({"idx": {"$in": list(indices)}})
            if video_id:
                conditions.append({"$or": [{"video_id": str(video_id)}, {"L": str(video_id)}]})
            for field, values in (("objects", objects), ("detection", detection)):
                if values:
                    parts = [{field: {"$regex": phrase_pattern(v), "$options": "i"}} for v in values]
                    conditions.append({"$or" if operator == "OR" else "$and": parts})
            query = {"$and": conditions} if conditions else {}
            return [d["idx"] for d in self.collection.find(query, {"idx": 1, "_id": 0}).limit(k) if "idx" in d]
        allowed = set(indices) if indices is not None else None
        return [idx for idx, doc in self._memory_store.items()
                if (allowed is None or idx in allowed)
                and self._match_in_memory(doc, detection, objects, operator, None, None, video_id)][:k]

    def _match_in_memory(self, doc, detection, objects, operator, text, asr_text, video_id):
        """Khớp dữ liệu bộ nhớ cục bộ khi không có kết nối cơ sở dữ liệu."""
        if video_id and str(doc.get("video_id") or doc.get("L")) != str(video_id):
            return False

        for field, values in (("objects", objects), ("detection", detection)):
            if not values:
                continue
            doc_objs = str(doc.get(field, ""))
            matches = [bool(re.search(phrase_pattern(o), doc_objs, re.IGNORECASE)) for o in values]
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
