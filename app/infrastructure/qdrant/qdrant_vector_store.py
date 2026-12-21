import os
import uuid
import logging
from typing import Optional, Any
import numpy as np

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue, MatchAny, Range,
    PayloadSchemaType,
)
from app.domain.ports.vector_store_port import VectorStorePort

logger = logging.getLogger(__name__)
COLLECTION_NAME = "aic2026_keyframes"


class QdrantVectorStore(VectorStorePort):
    """Quản lý kết nối và thực hiện các thao tác tìm kiếm vector tương đồng trên Qdrant."""

    def __init__(self, url: Optional[str] = None, api_key: Optional[str] = None):
        """Khởi tạo cấu hình kết nối tới Qdrant Server hoặc Qdrant Cloud."""
        self.url = url or os.getenv("QDRANT_URL", "http://localhost:6333")
        self.api_key = api_key or os.getenv("QDRANT_API_KEY", None)
        self.client: Optional[QdrantClient] = None
        self._memory_vectors: dict[int, np.ndarray] = {}
        self._available_vectors: Optional[set[str]] = None
        self.connect()

    def get_available_vectors(self) -> set[str]:
        """Lấy danh sách các named vectors thực tế có trong collection Qdrant."""
        if self._available_vectors is not None:
            return self._available_vectors
        if not self.client:
            return set()
        try:
            info = self.client.get_collection(COLLECTION_NAME)
            cfg = info.config.params.vectors
            if isinstance(cfg, dict):
                self._available_vectors = set(cfg.keys())
            else:
                self._available_vectors = {"jina"}
            return self._available_vectors
        except Exception as e:
            logger.debug("Could not inspect available vectors: %s", e)
            return {"jina", "beit3", "clip"}

    def get_payload_by_indices(self, indices: list[int]) -> list[dict[str, Any]]:
        """Lấy danh sách payload metadata của các keyframe trực tiếp từ Qdrant theo danh sách idx.

        LƯU Ý (2026-09-25): Trước đây hàm này đoán point_id bằng uuid5(f"frame_{idx}") rồi
        gọi client.retrieve(ids=...). Cách này CHỈ đúng với các điểm được nạp bằng scheme ID
        cũ. Các batch mới (L25, Batch 2) dùng scheme ID mới uuid5(f"{video_id}_{frame_id}")
        nên sẽ không bao giờ được tìm thấy qua retrieve-by-guessed-id, khiến payload "biến mất"
        một cách âm thầm trong HybridSearch/QA/TRAKE. Đã sửa: query trực tiếp theo field "idx"
        trong payload bằng scroll()+Filter, không phụ thuộc vào scheme sinh point_id.
        """
        if not self.client or not indices:
            return []
        try:
            retrieved, _ = self.client.scroll(
                collection_name=COLLECTION_NAME,
                scroll_filter=Filter(
                    must=[FieldCondition(key="idx", match=MatchAny(any=list(indices)))]
                ),
                with_payload=True,
                with_vectors=False,
                limit=len(indices),
            )
            mapping = {p.payload.get("idx"): p.payload for p in retrieved if p.payload}
            return [mapping[idx] for idx in indices if idx in mapping]
        except Exception as e:
            logger.warning("Could not retrieve payloads from Qdrant: %s", e)
            return []

    def list_video_ids(self) -> list[str]:
        """Lấy TOÀN BỘ video_id phân biệt có trong Qdrant (mọi collection L25/M/S/N, bất kể
        video đó đã có OCR/ASR trong MongoDB hay chưa).

        (2026-09-26) Trước đây "Lọc theo Video ID" trên UI dùng
        MongoMetadataRepository.list_video_ids() - hàm đó chỉ distinct('video_id') trên
        COLLECTION OCR của Mongo, nên video nào chưa được ingest OCR (vd một số video M-
        collection batch 2) sẽ hoàn toàn vắng mặt khỏi danh sách dù vẫn tồn tại đầy đủ trong
        Qdrant. Hàm này lấy trực tiếp từ Qdrant - nguồn duy nhất có đủ mọi video không phụ
        thuộc tiến độ ingest OCR/ASR.

        Ưu tiên Qdrant Facet API (client.facet(), có từ Qdrant server 1.10+ - server hiện tại
        1.19.0 đã hỗ trợ, và field 'video_id' đã có payload index sẵn trong _ensure_collection())
        vì nhanh hơn nhiều so với quét toàn bộ ~500k point. Nếu client/server không hỗ trợ facet
        (vd qdrant-client cài trên máy nào đó là bản cũ hơn), fallback về scroll() thủ công, chỉ
        đọc field 'video_id' (with_payload=["video_id"]) để nhẹ, phân trang bằng offset tới khi
        hết điểm.

        LƯU Ý (2026-09-26, đã xác minh trực tiếp bằng inspect.signature() trên qdrant-client
        1.19.1 - bản cài thật trên máy user): facet() của bản client này KHÔNG có tham số
        'offset' và KHÔNG phân trang cursor (FacetResponse chỉ có field 'hits', không có
        'next_page_offset') - khác với API 1 số bản/server khác. Gọi facet(offset=...) làm
        toàn bộ lệnh gọi ném lỗi "Unknown arguments: ['offset']", khiến facet() luôn fail và
        rơi vào nhánh except - ĐÃ SỬA: gọi facet() ĐÚNG 1 LẦN DUY NHẤT với 'limit' đủ lớn để
        lấy hết mọi giá trị phân biệt trong 1 lần (tổng số video_id phân biệt trong kho hiện
        chỉ vài trăm - N001..N100 x nhiều V, M01..M10 x ~31 video, S01, L21..L30 - không tới
        100.000), kèm exact=True để đảm bảo kết quả chính xác tuyệt đối (không xấp xỉ).
        """
        if not self.client:
            return []
        try:
            result = self.client.facet(
                collection_name=COLLECTION_NAME,
                key="video_id",
                limit=100_000,
                exact=True,
            )
            hits = getattr(result, "hits", None) or []
            video_ids = {str(hit.value) for hit in hits if getattr(hit, "value", None)}
            if video_ids:
                return sorted(video_ids)
        except Exception as e:
            logger.warning("Qdrant facet() không dùng được, fallback sang scroll() thủ công: %s", e)

        # Fallback: quét toàn bộ collection, chỉ lấy field 'video_id' (nhẹ hơn lấy cả payload).
        try:
            video_ids: set[str] = set()
            offset = None
            while True:
                points, offset = self.client.scroll(
                    collection_name=COLLECTION_NAME,
                    with_payload=["video_id"],
                    with_vectors=False,
                    limit=5000,
                    offset=offset,
                )
                for p in points:
                    vid = (p.payload or {}).get("video_id")
                    if vid:
                        video_ids.add(str(vid))
                if not offset or not points:
                    break
            return sorted(video_ids)
        except Exception as e:
            logger.error("list_video_ids (fallback scroll) thất bại: %s", e)
            return []

    def connect(self):
        """Thiết lập kết nối tới Qdrant client và đảm bảo collection đã được tạo."""
        try:
            timeout_val = 60.0 if ("localhost" in self.url or "127.0.0.1" in self.url) else 90.0
            self.client = QdrantClient(url=self.url, api_key=self.api_key, timeout=timeout_val, check_compatibility=False)
            self.client.get_collections()
            self._ensure_collection()
            logger.info("Successfully connected to Qdrant at %s", self.url)
        except Exception as e:
            logger.warning("Could not connect to Qdrant at %s (%s).", self.url, e)
            self.client = None

    def _ensure_collection(self):
        """Đảm bảo collection tồn tại với 3 không gian Named Vectors: beit3 (1024d) + clip (1280d) + jina (1024d).

        Migration tự động: Nếu collection cũ tồn tại với vector không tên (unnamed / single-vector
        schema từ QdrantVectorRepository), collection đó sẽ bị xóa và tạo lại với named vectors.
        Dữ liệu cũ cần được nạp lại sau khi migration.
        """
        if not self.client:
            return
        try:
            collections = [c.name for c in self.client.get_collections().collections]
            if COLLECTION_NAME in collections:
                # Kiểm tra xem collection có dùng named vectors chưa.
                # Nếu vectors_config là dict thì đã có named vectors, nếu là VectorParams đơn thì cần migrate.
                info = self.client.get_collection(COLLECTION_NAME)
                cfg = info.config.params.vectors
                if not isinstance(cfg, dict):
                    logger.warning(
                        "Collection '%s' dùng unnamed vector (schema cũ). Đang xóa và tạo lại với named vectors...",
                        COLLECTION_NAME,
                    )
                    self.client.delete_collection(COLLECTION_NAME)
                    collections = []  # Tiếp tục xuống để tạo mới
                else:
                    logger.info("Qdrant collection '%s' đã có named vectors, không cần migration.", COLLECTION_NAME)

            if COLLECTION_NAME not in collections:
                self.client.create_collection(
                    collection_name=COLLECTION_NAME,
                    vectors_config={
                        "jina": VectorParams(size=1024, distance=Distance.COSINE),
                    },
                )
                logger.info(
                    "Created Qdrant collection '%s' với Named Vector: jina(1024d)",
                    COLLECTION_NAME,
                )

            # Đảm bảo có payload index trên 'idx' (INTEGER) và 'video_id' (KEYWORD).
            #
            # LƯU DO (2026-09-25): get_payload_by_indices()/get_vector_by_idx() vừa được sửa để
            # lọc trực tiếp theo field 'idx' trong payload (scroll()+Filter) thay vì đoán point_id
            # - và mọi hàm xoá/lấy dữ liệu theo video (video_matrix, temporal_neighbors, các script
            # ingest xoá-trước-khi-nạp-lại) đều lọc theo 'video_id'. Không có payload index, Qdrant
            # vẫn trả kết quả ĐÚNG nhưng phải quét toàn bộ collection cho mỗi lần lọc (chậm dần khi
            # dữ liệu lớn lên qua nhiều batch). Tạo index 1 lần, idempotent - gọi lại nhiều lần
            # (mỗi lần khởi động app) không gây lỗi, Qdrant tự bỏ qua nếu index đã tồn tại.
            try:
                self.client.create_payload_index(
                    collection_name=COLLECTION_NAME,
                    field_name="idx",
                    field_schema=PayloadSchemaType.INTEGER,
                )
                self.client.create_payload_index(
                    collection_name=COLLECTION_NAME,
                    field_name="video_id",
                    field_schema=PayloadSchemaType.KEYWORD,
                )
            except Exception as e:
                logger.debug("Bỏ qua create_payload_index cho 'idx'/'video_id' (có thể đã tồn tại): %s", e)

            # Payload index cho các trường traffic detection/segmentation (N-collection, Batch 2) -
            # chỉ tồn tại trên các điểm đã được scripts/ingest_traffic_detections.py set_payload,
            # nhưng tạo index trước (idempotent, Qdrant tự bỏ qua nếu đã có) để structured_filter_search()
            # dùng Range filter nhanh ngay khi dữ liệu được nạp, không cần khởi động lại app.
            try:
                for field_name in (
                    "det_car_count", "det_person_count", "det_motorcycle_count",
                    "det_bus_count", "det_truck_count", "det_bicycle_count",
                    "vehicle_count",
                ):
                    self.client.create_payload_index(
                        collection_name=COLLECTION_NAME,
                        field_name=field_name,
                        field_schema=PayloadSchemaType.INTEGER,
                    )
                for field_name in ("seg_road", "seg_vehicle_ratio", "traffic_density_proxy"):
                    self.client.create_payload_index(
                        collection_name=COLLECTION_NAME,
                        field_name=field_name,
                        field_schema=PayloadSchemaType.FLOAT,
                    )
            except Exception as e:
                logger.debug("Bỏ qua create_payload_index cho các trường traffic (có thể đã tồn tại): %s", e)
        except Exception as e:
            logger.error("Failed to ensure Qdrant collection: %s", e)

    def set_payload_batch(self, updates: dict[str, dict[str, Any]]) -> int:
        """Merge thêm các trường payload vào các điểm ĐÃ TỒN TẠI, không cần re-supply vector.

        Dùng cho pipeline nạp dữ liệu traffic detection/segmentation (Batch 2, N-collection):
        mỗi điểm Qdrant có giá trị khác nhau (det_car_count, seg_road, ...) nên phải gọi
        client.set_payload() riêng cho từng point_id - client.set_payload() chỉ áp dụng ĐƯỢC
        1 payload dict cho toàn bộ danh sách points truyền vào, không hỗ trợ giá trị khác nhau
        theo từng điểm trong 1 lệnh duy nhất.

        Trả về số điểm đã set_payload thành công (lỗi từng điểm được log và bỏ qua, không
        làm hỏng các điểm còn lại trong batch).
        """
        if not self.client or not updates:
            return 0
        success = 0
        for point_id, fields in updates.items():
            if not fields:
                continue
            try:
                self.client.set_payload(
                    collection_name=COLLECTION_NAME,
                    payload=fields,
                    points=[point_id],
                )
                success += 1
            except Exception as e:
                logger.warning("set_payload_batch: lỗi set_payload cho point_id %s: %s", point_id, e)
        return success

    def structured_filter_search(
        self,
        range_filters: dict[str, tuple[Optional[float], Optional[float]]],
        video_id: Optional[str] = None,
        k: int = 100,
        candidate_indices: Optional[list[int]] = None,
    ) -> list[int]:
        """Return feasible frame IDs for numeric payload constraints (paper Eq. 7).

        candidate_indices restricts the filter to the retrieved pool. These IDs
        constrain the visual/OCR/ASR lists; they do not form a fourth rank source.
        """
        if not self.client or not range_filters or candidate_indices == []:
            return []
        try:
            conditions = []
            for field, bounds in range_filters.items():
                if not field or bounds is None:
                    continue
                lo, hi = bounds if isinstance(bounds, (tuple, list)) else (bounds, None)
                if lo is None and hi is None:
                    continue
                range_kwargs = {}
                if lo is not None:
                    range_kwargs["gte"] = float(lo)
                if hi is not None:
                    range_kwargs["lte"] = float(hi)
                conditions.append(FieldCondition(key=field, range=Range(**range_kwargs)))
            if not conditions:
                return []
            if video_id and str(video_id).strip():
                conditions.append(FieldCondition(key="video_id", match=MatchValue(value=str(video_id).strip())))
            if candidate_indices is not None:
                conditions.append(FieldCondition(key="idx", match=MatchAny(any=candidate_indices)))

            retrieved, _ = self.client.scroll(
                collection_name=COLLECTION_NAME,
                scroll_filter=Filter(must=conditions),
                with_payload=["idx"],
                with_vectors=False,
                limit=k,
            )
            return [p.payload["idx"] for p in retrieved if p.payload and isinstance(p.payload.get("idx"), int)]
        except Exception as e:
            logger.warning("structured_filter_search failed: %s", e)
            return []

    def keyframes_for_asr_span(self, span: dict, limit: int = 100) -> list[dict]:
        """Join ASR to indexed keyframes even when that video has no OCR records."""
        if not self.client or not span.get("video_id"):
            return []
        conditions = [FieldCondition(key="video_id", match=MatchValue(value=str(span["video_id"])))]
        if span.get("frame_start") is not None and span.get("frame_end") is not None:
            field, lo, hi = "frame_id", span["frame_start"], span["frame_end"]
        elif span.get("t_start") is not None and span.get("t_end") is not None:
            field, lo, hi = "frame_stamp", span["t_start"], span["t_end"]
        else:
            return []
        conditions.append(FieldCondition(key=field, range=Range(gte=float(lo), lte=float(hi))))
        try:
            points, _ = self.client.scroll(
                collection_name=COLLECTION_NAME, scroll_filter=Filter(must=conditions),
                with_payload=True, with_vectors=False, limit=limit,
            )
            return [dict(p.payload) for p in points if p.payload and p.payload.get("idx") is not None]
        except Exception as exc:
            logger.warning("ASR keyframe mapping unavailable: %s", type(exc).__name__)
            return []

    def upsert_point(self, idx: int, vector: list[float], payload: Optional[dict[str, Any]] = None) -> bool:
        """Nạp một vector keyframe và payload tương ứng vào collection Qdrant."""
        payload = payload or {}
        payload["idx"] = idx

        if isinstance(vector, dict):
            vec_data = vector
        else:
            vec_arr = np.array(vector, dtype=np.float32)
            norm = np.linalg.norm(vec_arr)
            if norm > 0:
                vec_arr = vec_arr / norm
            vec_data = {"beit3": vec_arr.tolist()}

        if self.client:
            try:
                point_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"frame_{idx}"))
                self.client.upsert(
                    collection_name=COLLECTION_NAME,
                    points=[
                        PointStruct(
                            id=point_uuid,
                            vector=vec_data,
                            payload=payload,
                        )
                    ]
                )
                return True
            except Exception as e:
                logger.error("Failed to upsert point idx %d into Qdrant: %s", idx, e)
                return False
        else:
            self._memory_vectors[idx] = np.array(vector, dtype=np.float32) if not isinstance(vector, dict) else list(vector.values())[0]
            return True

    def vector_search(
        self,
        query_vector: list[float],
        k: int = 100,
        video_id: Optional[str] = None,
        model_name: str = "jina",
    ) -> list[tuple[int, float]]:
        """Tìm kiếm ANN Cosine Similarity trên Qdrant theo Named Vector (jina, beit3 hoặc clip)."""
        target_vector_name = model_name.lower()
        if isinstance(query_vector, dict):
            query_vector = query_vector.get(target_vector_name) or query_vector.get("jina") or query_vector.get("beit3") or query_vector.get("clip") or list(query_vector.values())[0]

        q_vec = np.array(query_vector, dtype=np.float32)
        norm = np.linalg.norm(q_vec)
        if norm > 0:
            q_vec = q_vec / norm
        query_list = q_vec.tolist()

        if len(query_list) == 1280:
            target_vector_name = "clip"
        elif len(query_list) == 1024:
            if target_vector_name not in ["beit3", "jina"]:
                target_vector_name = "jina"
        elif len(query_list) == 768:
            target_vector_name = "jina"

        # Tự động ánh xạ sang vector thực tế có trong collection nếu target không tồn tại
        available = self.get_available_vectors()
        if available and target_vector_name not in available:
            if len(query_list) == 1024 and "jina" in available:
                target_vector_name = "jina"
            elif len(query_list) == 1024 and "beit3" in available:
                target_vector_name = "beit3"
            elif len(query_list) == 1280 and "clip" in available:
                target_vector_name = "clip"
            elif "jina" in available:
                target_vector_name = "jina"
            elif "beit3" in available:
                target_vector_name = "beit3"
            elif "clip" in available:
                target_vector_name = "clip"

        if self.client:
            try:
                query_filter = None
                if video_id and str(video_id).strip():
                    query_filter = Filter(
                        must=[
                            FieldCondition(key="video_id", match=MatchValue(value=str(video_id).strip()))
                        ]
                    )

                results = []
                try:
                    res_obj = self.client.query_points(
                        collection_name=COLLECTION_NAME,
                        query=query_list,
                        using=target_vector_name,
                        query_filter=query_filter,
                        limit=k,
                    )
                    results = res_obj.points
                except Exception as inner_err:
                    logger.error(
                        "query_points using='%s' failed: %s. Kiểm tra lại schema collection hoặc chạy lại server để trigger migration.",
                        target_vector_name,
                        inner_err,
                    )
                    return []

                res_tuples = []
                for res in results:
                    idx = res.payload.get("idx") if res.payload else None
                    if idx is None:
                        try:
                            idx = int(res.id)
                        except Exception:
                            pass
                    if idx is not None:
                        res_tuples.append((int(idx), float(res.score)))
                return res_tuples
            except Exception as e:
                logger.error("Qdrant vector search failed: %s", e)
                return []
        else:
            scores = []
            for idx, vec in self._memory_vectors.items():
                if len(vec) == len(q_vec):
                    sc = float(np.dot(vec, q_vec))
                    scores.append((idx, sc))
            scores.sort(key=lambda x: x[1], reverse=True)
            return scores[:k]

    def get_vector_by_idx(self, idx: int, model_name: str = "jina") -> Optional[list[float]]:
        """Lấy vector embedding của một keyframe theo chỉ số idx.

        LƯU Ý (2026-09-25): tương tự get_payload_by_indices, đã bỏ cách đoán point_id qua
        uuid5(f"frame_{idx}") + retrieve(ids=...) (chỉ đúng với scheme ID cũ) và thay bằng
        scroll()+Filter theo field "idx" trong payload, hoạt động đúng với mọi scheme ID.
        """
        if self.client:
            try:
                res, _ = self.client.scroll(
                    collection_name=COLLECTION_NAME,
                    scroll_filter=Filter(
                        must=[FieldCondition(key="idx", match=MatchValue(value=idx))]
                    ),
                    with_payload=False,
                    with_vectors=True,
                    limit=1,
                )
                if res and res[0].vector:
                    v = res[0].vector
                    if isinstance(v, dict):
                        return v.get(model_name.lower()) or v.get("jina") or v.get("beit3") or v.get("clip") or list(v.values())[0]
                    return v
            except Exception as e:
                logger.error("get_vector_by_idx failed: %s", e)
                return None
        elif idx in self._memory_vectors:
            vec = self._memory_vectors[idx]
            return vec.tolist() if hasattr(vec, "tolist") else list(vec)
        return None

    def video_matrix(self, video_id: str, using: str = "jina") -> tuple[list[int], list[int], list[dict], np.ndarray]:
        """Lấy toàn bộ keyframe của 1 video cùng ma trận vector đặc trưng [T, D] chuẩn hóa L2."""
        if not self.client:
            return [], [], [], np.zeros((0, 1024), dtype=np.float32)
        try:
            pts, _ = self.client.scroll(
                collection_name=COLLECTION_NAME,
                scroll_filter=Filter(must=[
                    FieldCondition(key="video_id", match=MatchValue(value=video_id))
                ]),
                with_payload=True,
                with_vectors=True,
                limit=10000
            )
            pts = sorted(pts, key=lambda p: p.payload.get("frame_id", 0) if p.payload else 0)
            frame_ids = [p.payload.get("frame_id", 0) for p in pts]
            orders = [p.payload.get("keyframe_order", 0) for p in pts]
            payloads = [p.payload for p in pts]
            vec_list = []
            for p in pts:
                v = p.vector
                vec = None
                if isinstance(v, dict):
                    vec = v.get(using)
                    if vec is None:
                        vec = v.get("jina") or v.get("beit3") or v.get("clip")
                        if vec is None and v:
                            vec = list(v.values())[0]
                elif v is not None:
                    vec = v
                if vec is not None:
                    vec_list.append(vec)
            V = np.asarray(vec_list, dtype=np.float32) if vec_list else np.zeros((0, 1024), dtype=np.float32)
            if V.shape[0] > 0:
                norms = np.linalg.norm(V, axis=1, keepdims=True)
                norms[norms == 0] = 1.0
                V = V / norms
            return frame_ids, orders, payloads, V
        except Exception as e:
            logger.error("video_matrix failed for %s: %s", video_id, e)
            return [], [], [], np.zeros((0, 1024), dtype=np.float32)

    def temporal_neighbors(self, video_id: str, keyframe_order: int, window: int = 10) -> list[dict]:
        """Lấy danh sách các keyframe lân cận theo keyframe_order trong cùng 1 video."""
        if not self.client:
            return []
        lo, hi = max(0, keyframe_order - window), keyframe_order + window
        try:
            pts, _ = self.client.scroll(
                collection_name=COLLECTION_NAME,
                scroll_filter=Filter(must=[
                    FieldCondition(key="video_id", match=MatchValue(value=video_id)),
                    FieldCondition(key="keyframe_order", range=Range(gte=lo, lte=hi))
                ]),
                with_payload=True,
                limit=2 * window + 1
            )
            return sorted([p.payload for p in pts if p.payload], key=lambda x: x.get("keyframe_order", 0))
        except Exception as e:
            logger.error("temporal_neighbors failed for %s: %s", video_id, e)
            return []
