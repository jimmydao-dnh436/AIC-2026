import os
import re
import json
import logging
from typing import Optional, Any
from pymongo import MongoClient, ASCENDING

logger = logging.getLogger(__name__)


class MongoMetadataRepository:
    """Quản lý lưu trữ metadata và thực hiện Fuzzy / Text Search trên MongoDB."""

    def __init__(self, uri: Optional[str] = None, db_name: Optional[str] = None):
        """Khởi tạo kết nối MongoDB và thiết lập database/collection."""
        from dotenv import load_dotenv
        load_dotenv()

        env_uri = os.getenv("MONGODB_URI", "").strip()
        env_db = os.getenv("MONGODB_DB", "").strip()

        self.uri = env_uri or uri or "mongodb://localhost:27017"
        self.db_name = env_db or db_name or "aic-2026"
        self.client: Optional[MongoClient] = None
        self.db = None
        self.collection = None
        self._memory_store: dict[int, dict[str, Any]] = {}
        self._asr_memory_store: list[dict[str, Any]] = []

        # Tự động nạp local cache frames.json & asr.json để làm giàu dữ liệu và hỗ trợ fallback
        self._load_local_caches()
        self.connect()

    def _load_local_caches(self):
        """Nạp frames.json và asr.json từ local cache để enrich metadata và hỗ trợ offline fallback."""
        cache_file = os.path.join("data", "local_cache", "frames.json")
        if os.path.exists(cache_file):
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    cached_docs = json.load(f)
                for doc in cached_docs:
                    idx = doc.get("idx")
                    if idx is not None:
                        self._memory_store[idx] = doc
                logger.info("Loaded %d cached frames into in-memory store from %s", len(self._memory_store), cache_file)
            except Exception as cache_err:
                logger.warning("Could not load local frames cache (%s)", cache_err)

        asr_cache_file = os.path.join("data", "local_cache", "asr.json")
        if os.path.exists(asr_cache_file):
            try:
                with open(asr_cache_file, "r", encoding="utf-8") as f:
                    self._asr_memory_store = json.load(f)
                logger.info("Loaded %d cached ASR segments from %s", len(self._asr_memory_store), asr_cache_file)
            except Exception as asr_err:
                logger.warning("Could not load local ASR cache (%s)", asr_err)

    def connect(self):
        """Thiết lập kết nối tới MongoDB và tạo index cho trường idx."""
        try:
            try:
                import certifi
                self.client = MongoClient(self.uri, tlsCAFile=certifi.where(), serverSelectionTimeoutMS=5000)
                self.client.admin.command('ping')
            except Exception:
                self.client = MongoClient(self.uri, serverSelectionTimeoutMS=5000)
                self.client.admin.command('ping')
            self.db = self.client[self.db_name]
            existing_cols = self.db.list_collection_names()
            if "ocr" in existing_cols:
                self.collection = self.db["ocr"]
            else:
                self.collection = self.db["frames"]
            self.collection.create_index([("idx", ASCENDING)], unique=True)
            logger.info("Successfully connected to MongoDB at %s (using '%s' collection)", self.uri, self.collection.name)
        except Exception as e:
            logger.warning("Could not connect to MongoDB (%s). Using fallback in-memory store.", e)
            self.client = None
            self.collection = None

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
        """Lấy thông tin chi tiết metadata của một keyframe theo chỉ số idx, tự động bổ sung trường thiếu từ cache."""
        doc = None
        if self.collection is not None:
            try:
                doc = self.collection.find_one({"idx": idx}, {"_id": 0})
            except Exception as e:
                logger.error("get_by_idx failed: %s", e)

        cached = self._memory_store.get(idx)
        if doc and cached:
            merged = dict(cached)
            merged.update(doc)
            return merged
        return doc or cached

    def get_by_indices(self, idx_list: list[int]) -> list[dict[str, Any]]:
        """Lấy danh sách các documents metadata theo danh sách idx và bảo toàn thứ tự ban đầu."""
        if not idx_list:
            return []

        doc_map = {}
        if self.collection is not None:
            try:
                cursor = self.collection.find({"idx": {"$in": idx_list}}, {"_id": 0})
                doc_map = {doc["idx"]: doc for doc in cursor}
            except Exception as e:
                logger.error("get_by_indices failed: %s", e)

        results = []
        for idx in idx_list:
            doc = doc_map.get(idx)
            cached = self._memory_store.get(idx)
            if doc and cached:
                merged = dict(cached)
                merged.update(doc)
                results.append(merged)
            elif doc:
                results.append(doc)
            elif cached:
                results.append(cached)
        return results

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
                db_results = list(cursor)
                if db_results:
                    return db_results
            except Exception as e:
                logger.error("get_by_video_id failed: %s", e)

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
                if video_ids:
                    return sorted([str(v) for v in video_ids if v])
            except Exception as e:
                logger.error("list_video_ids failed: %s", e)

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
        """Tìm kiếm mờ (Fuzzy / Text Search) trên metadata OCR, ASR, Objects và Detection."""
        asr_frame_indices: list[int] = []

        # 1. Xử lý tìm kiếm ASR (nếu có asr_text)
        if asr_text and asr_text.strip():
            asr_query = asr_text.strip()
            # A. Tìm kiếm trên MongoDB Atlas collection 'asr'
            if self.db is not None and "asr" in self.db.list_collection_names():
                try:
                    asr_filter: dict[str, Any] = {"text": {"$regex": re.escape(asr_query), "$options": "i"}}
                    if video_id:
                        asr_filter["$or"] = [{"video_id": video_id}, {"L": video_id}]
                    asr_cursor = self.db["asr"].find(
                        asr_filter,
                        {"_id": 0, "video_id": 1, "frame_start": 1, "frame_end": 1}
                    ).limit(max(k, 50))

                    or_conditions = []
                    for asr_doc in asr_cursor:
                        v_id = asr_doc.get("video_id")
                        f_start = asr_doc.get("frame_start", 0)
                        f_end = asr_doc.get("frame_end", 0)
                        if v_id:
                            or_conditions.append({
                                "video_id": v_id,
                                "frame_id": {"$gte": f_start, "$lte": f_end}
                            })

                    if or_conditions:
                        target_col = self.collection if self.collection is not None else self.db.get("frames")
                        if target_col is not None:
                            f_cursor = target_col.find(
                                {"$or": or_conditions},
                                {"_id": 0, "idx": 1}
                            ).limit(k)
                            for f_doc in f_cursor:
                                idx = f_doc.get("idx")
                                if idx is not None and idx not in asr_frame_indices:
                                    asr_frame_indices.append(idx)
                except Exception as asr_err:
                    logger.debug("ASR collection search failed: %s", asr_err)

            # B. Nếu MongoDB không tìm thấy hoặc offline fallback: tìm trong local cache
            if not asr_frame_indices and self._asr_memory_store:
                pat = re.compile(re.escape(asr_query), re.IGNORECASE)
                matched_segs = []
                for seg in self._asr_memory_store:
                    seg_vid = str(seg.get("video_id") or "")
                    if video_id and seg_vid != str(video_id):
                        continue
                    if pat.search(seg.get("text", "")):
                        matched_segs.append(seg)
                        if len(matched_segs) >= max(k, 50):
                            break

                for seg in matched_segs:
                    v_id = seg.get("video_id")
                    f_start = seg.get("frame_start", 0)
                    f_end = seg.get("frame_end", 0)
                    for idx, doc in self._memory_store.items():
                        doc_vid = str(doc.get("video_id") or doc.get("L") or "")
                        doc_fid = int(doc.get("frame_id", 0))
                        if doc_vid == v_id and f_start <= doc_fid <= f_end:
                            if idx not in asr_frame_indices:
                                asr_frame_indices.append(idx)
                            if len(asr_frame_indices) >= k:
                                break
                    if len(asr_frame_indices) >= k:
                        break

        # 2. Xử lý tìm kiếm Metadata trực tiếp trên collection (OCR, Objects, Detection)
        has_direct_filters = bool(text or detection or objects)
        direct_indices: list[int] = []

        if has_direct_filters:
            if self.collection is not None:
                # Thử dùng Atlas Search trước
                try:
                    pipeline = self._build_atlas_search_pipeline(
                        detection=detection,
                        objects=objects,
                        operator=operator,
                        text=text,
                        video_id=video_id,
                        k=k,
                    )
                    if pipeline:
                        results = list(self.collection.aggregate(pipeline))
                        direct_indices = [res["idx"] for res in results if "idx" in res]
                except Exception as e:
                    logger.debug("Atlas $search unavailable (%s). Using Regex fallback.", e)

                # Fallback sang Standard Mongo Query
                if not direct_indices:
                    try:
                        mongo_query = self._build_standard_mongo_query(
                            detection=detection,
                            objects=objects,
                            operator=operator,
                            text=text,
                            video_id=video_id,
                        )
                        if mongo_query:
                            cursor = self.collection.find(mongo_query, {"_id": 0, "idx": 1}).limit(k)
                            direct_indices = [doc["idx"] for doc in cursor if "idx" in doc]
                    except Exception as e:
                        logger.error("Standard mongo query failed: %s", e)

            # In-memory match nếu offline hoặc collection không trả về kết quả
            if not direct_indices and self._memory_store:
                for idx, doc in self._memory_store.items():
                    if self._match_in_memory(doc, detection, objects, operator, text, video_id):
                        direct_indices.append(idx)
                        if len(direct_indices) >= k:
                            break

        # 3. Hợp nhất kết quả giữa ASR và Direct Metadata
        if asr_frame_indices and direct_indices:
            if operator == "AND":
                intersection = [idx for idx in asr_frame_indices if idx in set(direct_indices)]
                if intersection:
                    return intersection[:k]
                return list(dict.fromkeys(asr_frame_indices + direct_indices))[:k]
            return list(dict.fromkeys(asr_frame_indices + direct_indices))[:k]
        elif asr_frame_indices:
            return asr_frame_indices[:k]
        elif direct_indices:
            return direct_indices[:k]

        return []

    def _build_atlas_search_pipeline(
        self,
        detection: Optional[list[str]],
        objects: Optional[list[str]],
        operator: str,
        text: Optional[str],
        video_id: Optional[str],
        k: int,
    ) -> list[dict[str, Any]]:
        """Xây dựng pipeline tổng hợp cho MongoDB Atlas Search ($search) trên collection metadata."""
        ob_query = []
        if objects:
            for obj in objects:
                ob_query.append({
                    "text": {
                        "query": obj,
                        "path": "objects",
                        "fuzzy": {"maxEdits": 1, "prefixLength": 2}
                    }
                })

        od_query = []
        if detection:
            for bb in detection:
                od_query.append({
                    "text": {
                        "query": bb,
                        "path": "detection",
                        "fuzzy": {"maxEdits": 1, "prefixLength": 2}
                    }
                })

        must_clauses = []
        if ob_query:
            must_clauses.append({"compound": {"must": ob_query}})
        if od_query:
            od_clause = {"compound": {"must": od_query}} if operator == "AND" else {"compound": {"should": od_query}}
            must_clauses.append(od_clause)

        if text:
            must_clauses.append({
                "text": {
                    "query": text,
                    "path": ["ocr_text", "text", "text_description"],
                    "fuzzy": {"maxEdits": 1, "prefixLength": 2}
                }
            })

        if not must_clauses:
            return []

        pipeline = [
            {"$search": {"index": "default", "compound": {"must": must_clauses}}},
        ]

        if video_id:
            pipeline.append({"$match": {"$or": [{"video_id": video_id}, {"L": video_id}]}})

        pipeline.extend([
            {"$limit": k},
            {"$project": {"_id": 0, "idx": 1}}
        ])
        return pipeline

    def _build_standard_mongo_query(
        self,
        detection: Optional[list[str]],
        objects: Optional[list[str]],
        operator: str,
        text: Optional[str],
        video_id: Optional[str],
    ) -> dict[str, Any]:
        """Xây dựng câu truy vấn MongoDB tiêu chuẩn sử dụng biểu thức chính quy (Regex)."""
        conditions = []

        if video_id:
            conditions.append({"$or": [{"video_id": video_id}, {"L": video_id}]})

        if objects:
            obj_conds = [{"objects": {"$regex": re.escape(o), "$options": "i"}} for o in objects]
            conditions.append({"$and": obj_conds} if operator == "AND" else {"$or": obj_conds})

        if detection:
            det_conds = [{"detection": {"$regex": re.escape(d), "$options": "i"}} for d in detection]
            conditions.append({"$and": det_conds} if operator == "AND" else {"$or": det_conds})

        if text:
            pattern = re.escape(text)
            conditions.append({
                "$or": [
                    {"ocr_text": {"$regex": pattern, "$options": "i"}},
                    {"text": {"$regex": pattern, "$options": "i"}},
                    {"text_description": {"$regex": pattern, "$options": "i"}},
                ]
            })

        if not conditions:
            return {}

        return {"$and": conditions} if len(conditions) > 1 else conditions[0]

    def _match_in_memory(self, doc, detection, objects, operator, text, video_id):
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

        return True

