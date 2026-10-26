"""Repository layer — nơi DUY NHẤT trong toàn bộ project import qdrant_client.

v2: Thêm:
  - Payload index cho `colors` và `ocr_text`
  - `metadata_search()` — filter thuần metadata, không cần vector
  - `get_point()` — lấy 1 point theo id (dùng cho Similar search)
  - `list_video_ids()` — liệt kê toàn bộ video_id distinct
"""
from abc import ABC, abstractmethod
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    MatchText,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    ScrollRequest,
    VectorParams,
)

import logging
logger = logging.getLogger(__name__)

COLLECTION_NAME = "aic2026_keyframes"


class VectorRepositoryPort(ABC):
    """Hợp đồng cho kho lưu trữ vector + payload."""

    @abstractmethod
    def upsert_vector(self, point_id: str, vector: list[float], payload: dict[str, Any]) -> None:
        """Nhánh nhanh: ghi vector + payload tối thiểu (metadata_ready=False)."""

    @abstractmethod
    def set_payload(self, point_id: str, payload: dict[str, Any]) -> None:
        """Nhánh chậm: merge thêm field metadata, KHÔNG đụng vào vector đã ghi."""

    @abstractmethod
    def hybrid_search(
        self, query_vector: list[float], must_filters: dict[str, Any] | None, top_k: int
    ) -> list[dict[str, Any]]:
        """Tìm kiếm vector + filter payload cùng lúc trong một lệnh gọi Qdrant."""

    @abstractmethod
    def metadata_search(
        self, must_filters: dict[str, Any], top_k: int
    ) -> list[dict[str, Any]]:
        """Tìm kiếm thuần metadata filter (không cần vector) — scroll + filter."""

    @abstractmethod
    def get_point(self, point_id: str) -> dict[str, Any] | None:
        """Lấy 1 point theo id, trả về dict {id, vector, payload} hoặc None."""

    @abstractmethod
    def list_video_ids(self) -> list[str]:
        """Liệt kê toàn bộ video_id distinct trong collection."""

    @abstractmethod
    def bulk_upsert(self, points: list[dict[str, Any]]) -> None:
        """Nạp NHIỀU point cùng lúc — dùng cho dữ liệu đã tính toán sẵn."""


class QdrantVectorRepository(VectorRepositoryPort):
    def __init__(self, client: QdrantClient, vector_size: int, bulk_parallel: int = 2):
        self._client = client
        self._vector_size = vector_size
        self._bulk_parallel = bulk_parallel
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        """Tạo collection với Named Vectors nếu chưa tồn tại.

        Named vectors: beit3 (1024d), clip (1280d), jina (1024d).
        Nếu collection cũ dùng unnamed vector (single-vector schema), sẽ bị xóa và tạo lại.
        """
        existing = [c.name for c in self._client.get_collections().collections]
        if COLLECTION_NAME in existing:
            # Migrate nếu collection cũ dùng unnamed vector
            info = self._client.get_collection(COLLECTION_NAME)
            cfg = info.config.params.vectors
            if not isinstance(cfg, dict):
                logger.warning(
                    "[VectorRepository] Collection '%s' dùng unnamed vector. Xóa và tạo lại với named vectors...",
                    COLLECTION_NAME,
                )
                self._client.delete_collection(COLLECTION_NAME)
                existing = []
            else:
                return  # Named vectors đã có, không cần làm gì thêm

        if COLLECTION_NAME not in existing:
            self._client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config={
                    "beit3": VectorParams(size=1024, distance=Distance.COSINE),
                    "clip": VectorParams(size=1280, distance=Distance.COSINE),
                    "jina": VectorParams(size=1024, distance=Distance.COSINE),
                },
            )
            self._create_payload_indexes()

    def _create_payload_indexes(self) -> None:
        """Payload index giúp filter nhanh trên tập dữ liệu lớn — Qdrant docs
        khuyến nghị tạo index cho mọi field dùng để filter thường xuyên."""
        for field_name, schema in [
            ("metadata_ready", PayloadSchemaType.BOOL),
            ("video_id", PayloadSchemaType.KEYWORD),
            ("objects", PayloadSchemaType.KEYWORD),
            ("colors", PayloadSchemaType.KEYWORD),      # MỚI
            ("ocr_text", PayloadSchemaType.TEXT),        # MỚI — full-text search
        ]:
            self._client.create_payload_index(
                collection_name=COLLECTION_NAME,
                field_name=field_name,
                field_schema=schema,
            )

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def upsert_vector(self, point_id: str, vector: list[float], payload: dict[str, Any]) -> None:
        self._client.upsert(
            collection_name=COLLECTION_NAME,
            wait=True,
            points=[PointStruct(id=point_id, vector=vector, payload=payload)],
        )

    def set_payload(self, point_id: str, payload: dict[str, Any]) -> None:
        self._client.set_payload(
            collection_name=COLLECTION_NAME,
            payload=payload,
            points=[point_id],
            wait=True,
        )

    # ------------------------------------------------------------------
    # Read / Search
    # ------------------------------------------------------------------

    def hybrid_search(
        self,
        query_vector: list[float],
        must_filters: dict[str, Any] | None,
        top_k: int,
        using: str | None = None,
    ) -> list[dict[str, Any]]:
        """Tìm kiếm vector + filter payload.

        Args:
            using: Tên named vector để tìm kiếm (\"beit3\", \"clip\", \"jina\").
                   Mặc định lấy từ env ACTIVE_MODEL, fallback \"jina\".
        """
        import os
        vector_name = using or (os.getenv("ACTIVE_MODEL", "jina") or "jina").strip().lower()
        query_filter = self._build_filter(must_filters) if must_filters else None
        result = self._client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            using=vector_name,
            query_filter=query_filter,
            with_payload=True,
            limit=top_k,
        ).points
        return [
            {"id": str(point.id), "score": point.score, "payload": point.payload or {}}
            for point in result
        ]

    def metadata_search(
        self, must_filters: dict[str, Any], top_k: int
    ) -> list[dict[str, Any]]:
        """Scroll-based search: không dùng vector, chỉ dựa vào payload filter."""
        query_filter = self._build_filter(must_filters)
        result = self._client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=query_filter,
            with_payload=True,
            with_vectors=False,
            limit=top_k,
        )
        points = result[0]  # (points, next_page_offset)
        return [
            {"id": str(p.id), "score": 1.0, "payload": p.payload or {}}
            for p in points
        ]

    def get_point(self, point_id: str) -> dict[str, Any] | None:
        results = self._client.retrieve(
            collection_name=COLLECTION_NAME,
            ids=[point_id],
            with_payload=True,
            with_vectors=True,
        )
        if not results:
            return None
        p = results[0]
        return {"id": str(p.id), "vector": p.vector, "payload": p.payload or {}}

    def list_video_ids(self) -> list[str]:
        """Scroll toàn bộ collection, thu thập video_id unique.
        
        Với dataset lớn, nên dùng Qdrant facet API (khi available) hoặc
        cache kết quả này ở tầng trên.
        """
        video_ids: set[str] = set()
        offset = None
        while True:
            points, next_offset = self._client.scroll(
                collection_name=COLLECTION_NAME,
                with_payload=["video_id"],
                with_vectors=False,
                limit=250,
                offset=offset,
            )
            for p in points:
                if p.payload and "video_id" in p.payload:
                    video_ids.add(p.payload["video_id"])
            if next_offset is None:
                break
            offset = next_offset
        return sorted(video_ids)

    # ------------------------------------------------------------------
    # Bulk
    # ------------------------------------------------------------------

    def bulk_upsert(self, points: list[dict[str, Any]]) -> None:
        """Dùng client.upload_points thay vì client.upsert — Qdrant docs
        khuyến nghị hàm này cho nạp số lượng lớn vì nó tự lo batching, retry
        khi lỗi mạng, và chạy nhiều luồng song song (`parallel`), khác
        upsert() vốn thiết kế cho ghi từng point một lúc hệ thống đang chạy.
        """
        point_structs = [
            PointStruct(id=p["id"], vector=p["vector"], payload=p["payload"]) for p in points
        ]
        self._client.upload_points(
            collection_name=COLLECTION_NAME,
            points=point_structs,
            parallel=self._bulk_parallel,
            max_retries=3,
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _build_filter(self, must_filters: dict[str, Any]) -> Filter:
        """Chuyển dict filter sang Qdrant Filter object.
        
        Hỗ trợ các kiểu giá trị:
          - bool / int / str  → MatchValue
          - list[str]         → MatchAny (khớp nếu payload chứa BẤT KỲ giá trị nào)
          - {"$text": str}    → MatchText (full-text search — chỉ dùng cho TEXT index)
        """
        conditions = []
        for key, value in must_filters.items():
            if isinstance(value, dict) and "$text" in value:
                conditions.append(
                    FieldCondition(key=key, match=MatchText(text=value["$text"]))
                )
            elif isinstance(value, list):
                conditions.append(
                    FieldCondition(key=key, match=MatchAny(any=value))
                )
            else:
                conditions.append(
                    FieldCondition(key=key, match=MatchValue(value=value))
                )
        return Filter(must=conditions)
