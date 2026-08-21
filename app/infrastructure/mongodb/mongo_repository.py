import os
import re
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
        self.connect()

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

    def _search_asr_collection(self, asr_text: str, video_id: Optional[str] = None, k: int = 100) -> list[int]:
        """Tìm kiếm mờ (Fuzzy Search) trên collection 'asr' của MongoDB Cloud và ánh xạ sang danh sách idx keyframe tương ứng."""
        if not asr_text or not asr_text.strip() or self.db is None:
            return []

        clean_text = asr_text.strip()
        tokens = [w.strip() for w in re.split(r'[\s,.;:!?\-+]+', clean_text) if len(w.strip()) >= 2]
        if not tokens:
            tokens = [clean_text]

        try:
            asr_col = self.db["asr"]
            filter_query: dict[str, Any] = {}
            if video_id and str(video_id).strip():
                filter_query["video_id"] = str(video_id).strip()

            # 1. Tìm kiếm đa từ khóa trên collection 'asr' (25.168 documents)
            token_conditions = [{"text": {"$regex": re.escape(t), "$options": "i"}} for t in tokens[:8]]
            if len(tokens) > 1:
                search_query = {"$and": [filter_query, {"$or": token_conditions}]} if filter_query else {"$or": token_conditions}
            else:
                search_query = {"$and": [filter_query, token_conditions[0]]} if filter_query else token_conditions[0]

            cursor = asr_col.find(
                search_query,
                {"_id": 0, "video_id": 1, "frame_start": 1, "frame_end": 1, "t_start": 1, "t_end": 1, "text": 1}
            ).limit(200)
            asr_docs = list(cursor)

            if not asr_docs:
                return []

            # 2. Chấm điểm độ khớp từ khóa (Keyword Match Scoring)
            def score_asr_doc(doc: dict[str, Any]) -> float:
                doc_text = str(doc.get("text", "")).lower()
                if clean_text.lower() in doc_text:
                    return 10.0 + len(clean_text)
                return sum(1.0 for t in tokens if t.lower() in doc_text)

            asr_docs.sort(key=score_asr_doc, reverse=True)

            # 3. Gom các khoảng frame của các đoạn ASR điểm cao nhất
            frame_conditions = []
            seen_spans = set()
            for doc in asr_docs[:50]:
                v_id = doc.get("video_id")
                f_start = doc.get("frame_start", 0)
                f_end = doc.get("frame_end", 0)
                if not f_start and not f_end and "t_start" in doc:
                    f_start = int(doc.get("t_start", 0) * 25)
                    f_end = int(doc.get("t_end", 0) * 25)

                if v_id and (v_id, f_start, f_end) not in seen_spans:
                    seen_spans.add((v_id, f_start, f_end))
                    frame_conditions.append({
                        "video_id": v_id,
                        "frame_id": {"$gte": max(0, f_start - 25), "$lte": f_end + 25}
                    })

            if not frame_conditions:
                return []

            # 4. Truy vấn lấy danh sách keyframe idx từ collection 'ocr' (chứa toàn bộ 317.961 keyframes)
            target_col = self.collection if self.collection is not None else self.db["ocr"]
            matched_indices = []
            batch_size = 25
            for i in range(0, len(frame_conditions), batch_size):
                chunk = frame_conditions[i : i + batch_size]
                f_cursor = target_col.find(
                    {"$or": chunk},
                    {"_id": 0, "idx": 1, "frame_id": 1, "video_id": 1}
                ).limit(k * 2)
                for f_doc in f_cursor:
                    idx = f_doc.get("idx")
                    if idx is not None and idx not in matched_indices:
                        matched_indices.append(int(idx))
                        if len(matched_indices) >= k:
                            break
                if len(matched_indices) >= k:
                    break

            return matched_indices[:k]
        except Exception as e:
            logger.error("ASR search on MongoDB failed: %s", e)
            return []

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
        if self.collection is None and not self._memory_store:
            return []

        # 1. Nếu chỉ tìm ASR (Lời thoại) -> Sử dụng luồng ASR Fuzzy Search chuyên biệt
        if asr_text and not text and not objects and not detection:
            return self._search_asr_collection(asr_text=asr_text, video_id=video_id, k=k)

        asr_frame_indices = []
        if asr_text:
            asr_frame_indices = self._search_asr_collection(asr_text=asr_text, video_id=video_id, k=k)

        if self.collection is not None:
            try:
                pipeline = self._build_atlas_search_pipeline(
                    detection=detection,
                    objects=objects,
                    operator=operator,
                    text=text,
                    asr_text=None,
                    video_id=video_id,
                    k=k,
                )
                results = list(self.collection.aggregate(pipeline))
                if results:
                    direct_indices = [res["idx"] for res in results if "idx" in res]
                    combined = list(dict.fromkeys(asr_frame_indices + direct_indices))
                    return combined[:k]
            except Exception as e:
                logger.debug("Atlas $search unavailable (%s). Using Regex fallback.", e)

            try:
                mongo_query = self._build_standard_mongo_query(
                    detection=detection,
                    objects=objects,
                    operator=operator,
                    text=text,
                    asr_text=None,
                    video_id=video_id,
                )
                direct_indices = []
                if mongo_query:
                    cursor = self.collection.find(mongo_query, {"_id": 0, "idx": 1}).limit(k)
                    direct_indices = [doc["idx"] for doc in cursor if "idx" in doc]
                combined = list(dict.fromkeys(asr_frame_indices + direct_indices))
                return combined[:k]
            except Exception as e:
                logger.error("Standard mongo query failed: %s", e)
                return asr_frame_indices[:k]
        else:
            matched_indices = []
            for idx, doc in self._memory_store.items():
                if self._match_in_memory(doc, detection, objects, operator, text, asr_text, video_id):
                    matched_indices.append(idx)
                    if len(matched_indices) >= k:
                        break
            return matched_indices

    def _build_atlas_search_pipeline(
        self,
        detection: Optional[list[str]],
        objects: Optional[list[str]],
        operator: str,
        text: Optional[str],
        asr_text: Optional[str],
        video_id: Optional[str],
        k: int,
    ) -> list[dict[str, Any]]:
        """Xây dựng pipeline tổng hợp cho MongoDB Atlas Search ($search)."""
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

        if asr_text:
            must_clauses.append({
                "text": {
                    "query": asr_text,
                    "path": "asr_text",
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
        asr_text: Optional[str],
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

        if asr_text:
            pattern = re.escape(asr_text)
            conditions.append({"asr_text": {"$regex": pattern, "$options": "i"}})

        if not conditions:
            return {}

        return {"$and": conditions} if len(conditions) > 1 else conditions[0]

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
