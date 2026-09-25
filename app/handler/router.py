import asyncio
import logging
import re
from typing import Any, Optional
from fastapi import APIRouter, Depends, Request
from dependency_injector.wiring import Provide, inject

from app.container import Container
from app.domain.enums.task_type import TaskType
from app.application.services.vector_search_service import VectorSearchService
from app.application.services.ocr_search_service import OCRSearchService
from app.application.services.asr_search_service import ASRSearchService
from app.application.services.similar_search_service import SimilarSearchService
from app.application.services.hybrid_search_service import HybridSearchService
from app.application.services.reranking_service import RerankingService
from app.application.services.qa_answering_service import QAAnsweringService
from app.application.services.trake_alignment_service import TRAKEAlignmentService
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore

logger = logging.getLogger(__name__)
router = APIRouter()

# Ánh xạ tên field "min_*" phía frontend (KIS advanced filter / tab Traffic Analytics) sang đúng
# tên field payload thật đã được scripts/ingest_traffic_detections.py ghi vào Qdrant/Mongo. Chỉ
# áp dụng cho 298 video N-collection có dữ liệu detection/segmentation.
TRAFFIC_MIN_FIELD_MAP: dict[str, str] = {
    "min_car_count": "det_car_count",
    "min_person_count": "det_person_count",
    "min_motorcycle_count": "det_motorcycle_count",
    "min_bus_count": "det_bus_count",
    "min_truck_count": "det_truck_count",
    "min_bicycle_count": "det_bicycle_count",
    "min_vehicle_count": "vehicle_count",
    "min_road_ratio": "seg_road",
    "min_vehicle_ratio": "seg_vehicle_ratio",
    "min_traffic_density": "traffic_density_proxy",
}


def _resolve_traffic_filter(raw: Optional[dict[str, Any]]) -> Optional[dict[str, float]]:
    """Chuyển dict {min_car_count: 3, ...} (tên hiển thị) sang {det_car_count: 3.0, ...} (tên
    field payload thật) - bỏ qua key không nhận diện được hoặc giá trị rỗng/không hợp lệ."""
    if not raw or not isinstance(raw, dict):
        return None
    resolved: dict[str, float] = {}
    for key, val in raw.items():
        field = TRAFFIC_MIN_FIELD_MAP.get(key, key if key in TRAFFIC_MIN_FIELD_MAP.values() else None)
        if not field or val is None or val == "":
            continue
        try:
            resolved[field] = float(val)
        except (TypeError, ValueError):
            continue
    return resolved or None

# Pattern nhận diện prefix event linh hoạt: E1, E1:, Event 1, Sự kiện 1, 1., 1), 2) ...
_EVENT_PREFIX_RE = re.compile(
    r'^(?:(?:E|Event|Sự kiện|Su kien)\s*\d+[:\.\-\)\s]\s*|\d+[:\.\)]\s*)',
    re.IGNORECASE
)
# Dòng hướng dẫn như "tìm các sự kiện sau:", "các sự kiện:"
_GUIDE_LINE_RE = re.compile(
    r'^(tim|find|tìm|các|cac)\s*(cac|các)?\s*(su kien|sự kiện|event)',
    re.IGNORECASE
)


def _parse_trake_raw_query(raw: str) -> tuple[str, list[str]]:
    """
    Tách câu query TRAKE phức tạp (format BTC) thành (overall_description, event_list).

    Hỗ trợ:
      - Dòng đầu là overall description trước khi gặp E1/E2/...
      - Prefix event: E1:, E2:, 1., 2., v.v.
      - Dòng không có prefix → fallback split theo newline
    """
    if not raw or not raw.strip():
        return '', []

    lines = [l.strip() for l in raw.split('\n') if l.strip()]
    event_lines: list[str] = []
    overall_lines: list[str] = []
    seen_event = False

    for line in lines:
        if _EVENT_PREFIX_RE.match(line):
            seen_event = True
            content = _EVENT_PREFIX_RE.sub('', line).strip()
            if content:
                event_lines.append(content)
        elif not seen_event:
            if not _GUIDE_LINE_RE.match(line):
                overall_lines.append(line)
        # Sau khi đã thấy event, bỏ qua dòng không phải event prefix
        # (thường là phần giải thích thêm trong cùng event — đã gộp vào line trước)

    # Nếu không có event nào → fallback split theo #/;/dòng
    if not event_lines:
        fallback = [s.strip() for s in re.split(r'[#;]+|\n', raw) if s.strip()]
        return '', fallback

    overall = ' '.join(overall_lines).strip()
    return overall, event_lines




@router.get("/health", tags=["system"])
@router.get("/api/health", tags=["system"])
@inject
def health(
    vector_service: VectorSearchService = Depends(Provide[Container.vector_search_service]),
) -> dict:
    """Kiểm tra trạng thái hoạt động của hệ thống backend và model đang active."""
    return {
        "status": "ok",
        "ok": True,
        "active_model": vector_service.active_model,
        "model_name": vector_service.active_model.upper(),
    }


@router.get("/videos", tags=["utility"])
@router.get("/api/videos", tags=["utility"])
@inject
def list_videos(
    mongo_repo: MongoMetadataRepository = Depends(Provide[Container.mongo_repo]),
) -> dict:
    """Lấy danh sách tất cả các video_id có trong cơ sở dữ liệu."""
    video_ids = mongo_repo.list_video_ids()
    return {
        "status": "ok",
        "ok": True,
        "video_ids": video_ids,
        "data": {"video_ids": video_ids},
        "total": len(video_ids)
    }


@router.post("/search", tags=["search"])
@router.post("/api/search", tags=["search"])
@inject
async def search_main(
    request: Request,
    hybrid_service: HybridSearchService = Depends(Provide[Container.hybrid_search_service]),
    vector_service: VectorSearchService = Depends(Provide[Container.vector_search_service]),
    ocr_service: OCRSearchService = Depends(Provide[Container.ocr_search_service]),
    asr_service: ASRSearchService = Depends(Provide[Container.asr_search_service]),
    similar_service: SimilarSearchService = Depends(Provide[Container.similar_search_service]),
    reranking_service: RerankingService = Depends(Provide[Container.reranking_service]),
) -> dict:
    """Xử lý tìm kiếm chính cho các bài toán KIS, QA và TRAKE qua Text, OCR, ASR hoặc Vector Similarity."""
    data = await request.json() or {}

    mode = data.get("mode", "text")
    task_type_str = data.get("task_type", "kis").lower()

    try:
        task_type = TaskType(task_type_str)
    except ValueError:
        task_type = TaskType.KIS

    query_text = data.get("query_text") or data.get("query1")
    query2 = data.get("query2")
    query3 = data.get("query3")
    ocr_query = data.get("ocr_query") or data.get("ocr_filter") or data.get("text") or (query_text if mode == "ocr" else None)
    asr_query = data.get("asr_query") or data.get("audio_query") or data.get("asr_text") or (query_text if mode == "asr" else None)
    similar_id = data.get("similar_to_point_id") or data.get("similar_point_id") or data.get("point_id")
    traffic_filter = _resolve_traffic_filter(data.get("traffic_filter"))

    # Tự động nhận diện search riêng bằng OCR hoặc ASR khi người dùng chỉ nhập 1 nguồn duy nhất.
    # Không tự chuyển sang mode "ocr"/"asr" thuần nếu có traffic_filter - 2 mode đó KHÔNG hỗ trợ
    # lọc traffic (chỉ hybrid_service.search() mới có luồng thứ 4 xử lý traffic_filter).
    if mode in ["text", "hybrid", None, ""]:
        if ocr_query and not query_text and not asr_query and not traffic_filter:
            mode = "ocr"
        elif asr_query and not query_text and not ocr_query and not traffic_filter:
            mode = "asr"

    video_id = data.get("video_id_filter") or data.get("video_id") or data.get("L")
    object_filter = data.get("object_filter")
    objects = data.get("objects")
    if object_filter and not objects:
        objects = [object_filter]
    elif isinstance(objects, str):
        objects = [x.strip() for x in objects.split(",") if x.strip()]

    detection = data.get("detection")
    if isinstance(detection, str):
        detection = [x.strip() for x in detection.split(",") if x.strip()]

    operator = (data.get("operator") or "AND").upper()
    k = int(data.get("top_k") or data.get("k") or 100)
    model_name = data.get("model", "jina")
    augment = bool(data.get("augment", False))
    temporal_fuzzy = int(data.get("temporal_fuzzy", -1))
    language = data.get("language", "Vie")

    # Danh sách point_id (idx) các frame đã bị user blacklist — backend sẽ bỏ qua và đi tìm frame mới
    raw_exclude = data.get("exclude_point_ids") or []
    exclude_indices: set[int] = set()
    for pid in raw_exclude:
        try:
            exclude_indices.add(int(pid))
        except (TypeError, ValueError):
            pass
    if exclude_indices:
        logger.info("Frame blacklist: bỏ qua %d frames đã bị loại: %s",
                    len(exclude_indices), sorted(exclude_indices)[:10])

    docs = []

    if mode == "ocr":
        docs = ocr_service.search(
            ocr_query=ocr_query or query_text, objects=objects, detection=detection,
            operator=operator, video_id=video_id, k=k + len(exclude_indices) if exclude_indices else k
        )
        if exclude_indices:
            docs = [d for d in docs if d.get("idx") not in exclude_indices]
    elif mode == "asr":
        docs = asr_service.search(
            asr_query=asr_query or query_text or "", video_id=video_id,
            k=k + len(exclude_indices) if exclude_indices else k, model_name=model_name
        )
        if exclude_indices:
            docs = [d for d in docs if d.get("idx") not in exclude_indices]
    elif mode == "similar":
        docs = similar_service.search(
            point_id=str(similar_id or ""), k=k + len(exclude_indices) if exclude_indices else k, video_id=video_id
        )
        if exclude_indices:
            docs = [d for d in docs if d.get("idx") not in exclude_indices]
    else:
        docs = hybrid_service.search(
            query1=query_text, query2=query2, query3=query3,
            detection=detection, objects=objects, operator=operator,
            text=ocr_query, asr_text=asr_query, temporal_fuzzy=temporal_fuzzy,
            language=language, model_name=model_name, augment=augment,
            video_id=video_id, k=k,
            exclude_indices=exclude_indices if exclude_indices else None,
            traffic_filter=traffic_filter,
        )

    ranked_docs = reranking_service.rerank_docs(docs, task_type=task_type)
    results = [_normalize_doc(d, idx_rank=i+1) for i, d in enumerate(ranked_docs[:k])]

    return {
        "ok": True,
        "count": len(results),
        "total": len(results),
        "data": {"results": results},
        "results": results,
        "query_info": {
            "mode": mode,
            "task_type": task_type,
            "top_k": k,
            "excluded_count": len(exclude_indices),
        }
    }


@router.post("/api/v1/search/text", tags=["search-v1"])
@inject
async def search_v1_text(
    request: Request,
    hybrid_service: HybridSearchService = Depends(Provide[Container.hybrid_search_service]),
) -> dict:
    """Tìm kiếm thuần ngữ nghĩa văn bản qua vector embedding."""
    data = await request.json() or {}
    docs = hybrid_service.search(
        query1=data.get("query_text"),
        video_id=data.get("video_id_filter"),
        k=int(data.get("top_k", 100)),
        model_name=data.get("model", "jina")
    )
    results = [_normalize_doc(d, i+1) for i, d in enumerate(docs)]
    return {"ok": True, "count": len(results), "results": results}


@router.post("/api/v1/search/ocr", tags=["search-v1"])
@inject
async def search_v1_ocr(
    request: Request,
    ocr_service: OCRSearchService = Depends(Provide[Container.ocr_search_service]),
) -> dict:
    """Tìm kiếm khung hình theo từ khóa OCR xuất hiện trên ảnh."""
    data = await request.json() or {}
    docs = ocr_service.search(
        ocr_query=data.get("ocr_query"),
        video_id=data.get("video_id_filter"),
        k=int(data.get("top_k", 100))
    )
    results = [_normalize_doc(d, i+1) for i, d in enumerate(docs)]
    return {"ok": True, "count": len(results), "results": results}


@router.post("/api/v1/search/asr", tags=["search-v1"])
@inject
async def search_v1_asr(
    request: Request,
    asr_service: ASRSearchService = Depends(Provide[Container.asr_search_service]),
) -> dict:
    """Tìm kiếm khung hình theo từ khóa lời thoại trong video."""
    data = await request.json() or {}
    docs = asr_service.search(
        asr_query=data.get("asr_query", ""),
        video_id=data.get("video_id_filter"),
        k=int(data.get("top_k", 100))
    )
    results = [_normalize_doc(d, i+1) for i, d in enumerate(docs)]
    return {"ok": True, "count": len(results), "results": results}


@router.post("/api/v1/search/similar", tags=["search-v1"])
@inject
async def search_v1_similar(
    request: Request,
    similar_service: SimilarSearchService = Depends(Provide[Container.similar_search_service]),
) -> dict:
    """Tìm các khung hình có độ tương đồng cao với một khung hình cho trước."""
    data = await request.json() or {}
    docs = similar_service.search(
        point_id=str(data.get("similar_to_point_id", "")),
        k=int(data.get("top_k", 100))
    )
    results = [_normalize_doc(d, i+1) for i, d in enumerate(docs)]
    return {"ok": True, "count": len(results), "results": results}


@router.post("/qa/answer", tags=["qa"])
@router.post("/api/qa/answer", tags=["qa"])
@router.post("/api/v1/qa/answer", tags=["qa"])
@inject
async def qa_answer(
    request: Request,
    qa_service: QAAnsweringService = Depends(Provide[Container.qa_answering_service]),
) -> dict:
    """Truy xuất Top-K khung hình bằng chứng cho bài toán Video QA (người dùng tự trả lời)."""
    data = await request.json() or {}
    question = data.get("question") or data.get("query") or data.get("query_text") or ""
    video_id = data.get("video_id") or data.get("video_id_filter")
    ocr_query = data.get("ocr_query") or data.get("ocr_filter") or data.get("text")
    asr_query = data.get("asr_query") or data.get("audio_query") or data.get("asr_text")
    model_name = data.get("model", "jina")
    top_k = int(data.get("top_k") or data.get("k") or 20)

    # Danh sách frame đã bị blacklist — bỏ qua khi tìm kiếm evidence
    raw_exclude_qa = data.get("exclude_point_ids") or []
    exclude_indices_qa: set[int] = set()
    for pid in raw_exclude_qa:
        try:
            exclude_indices_qa.add(int(pid))
        except (TypeError, ValueError):
            pass

    result = qa_service.answer_question(
        question=question,
        video_id_filter=video_id,
        ocr_query=ocr_query,
        asr_query=asr_query,
        model_name=model_name,
        top_k=top_k,
        exclude_indices=exclude_indices_qa if exclude_indices_qa else None,
    )

    candidates = result.get("candidate_frames", [])
    result["results"] = [_normalize_doc(d, i+1) for i, d in enumerate(candidates)]
    return {"ok": True, "data": result, **result}


@router.post("/trake/align", tags=["trake"])
@router.post("/api/trake/align", tags=["trake"])
@router.post("/api/v1/trake/align", tags=["trake"])
@inject
async def trake_align(
    request: Request,
    trake_service: TRAKEAlignmentService = Depends(Provide[Container.trake_alignment_service]),
) -> dict:
    """Thực hiện truy xuất video và căn chỉnh chuỗi sự kiện tuần tự theo thời gian cho bài toán TRAKE."""
    try:
        data = await request.json() or {}
        event_descriptions = data.get("event_descriptions") or data.get("events") or []

        # Xử lý khi event_descriptions rỗng nhưng có query_text hoặc query
        if not event_descriptions and (data.get("query_text") or data.get("query")):
            raw_q = data.get("query_text") or data.get("query")
            overall, event_descriptions = _parse_trake_raw_query(raw_q)
            if not data.get("overall_description"):
                data["overall_description"] = overall

        # Xử lý khi event_descriptions là raw string nhiều dòng (format BTC)
        if isinstance(event_descriptions, str):
            overall, event_descriptions = _parse_trake_raw_query(event_descriptions)
            if not data.get("overall_description"):
                data["overall_description"] = overall
        elif isinstance(event_descriptions, list) and len(event_descriptions) == 1:
            # Người dùng paste cả query vào 1 phần tử list → thử parse
            single = event_descriptions[0].strip()
            if '\n' in single or re.search(r'E\d+[:\.]', single):
                overall, event_descriptions = _parse_trake_raw_query(single)
                if not data.get("overall_description"):
                    data["overall_description"] = overall

        # Fallback sang query keys query1/query2/query3/query4
        if not event_descriptions:
            for k in ["query1", "query2", "query3", "query4"]:
                if data.get(k):
                    event_descriptions.append(data.get(k))

        overall_description = data.get("overall_description") or data.get("query_text")
        ocr_query = data.get("ocr_query") or data.get("ocr_filter") or data.get("text")
        asr_query = data.get("asr_query") or data.get("audio_query") or data.get("asr_text")
        top_k_videos = int(data.get("top_k_videos", 25))
        max_submissions = int(data.get("max_submissions", 100))
        exclude_video_ids = data.get("exclude_video_ids") or data.get("exclude_ids") or []
        if isinstance(exclude_video_ids, str):
            exclude_video_ids = [v.strip() for v in exclude_video_ids.split(",") if v.strip()]

        logger.info(
            "TRAKE align: %d events, overall=%r, ocr=%r, asr=%r, top_k_videos=%d, exclude=%d videos",
            len(event_descriptions), (overall_description or '')[:80], ocr_query, asr_query, top_k_videos, len(exclude_video_ids)
        )

        result = await asyncio.to_thread(
            trake_service.process_trake,
            event_descriptions=event_descriptions,
            overall_description=overall_description,
            ocr_query=ocr_query,
            asr_query=asr_query,
            top_k_videos=top_k_videos,
            max_submissions=max_submissions,
            exclude_video_ids=exclude_video_ids,
        )
        return result
    except Exception as e:
        logger.error("Lỗi trong trake_align: %s", e, exc_info=True)
        return {"ok": False, "error": f"Lỗi xử lý TRAKE: {str(e)}"}


@router.get("/trake/span-keyframes", tags=["trake"])
@router.get("/api/trake/span-keyframes", tags=["trake"])
@inject
async def get_trake_span_keyframes_endpoint(
    video_id: str,
    first_frame: int,
    last_frame: int,
    margin: int = 15,
    trake_service: TRAKEAlignmentService = Depends(Provide[Container.trake_alignment_service]),
) -> dict:
    """Lấy danh sách keyframes lân cận chuỗi sự kiện [E1-margin ... EN+margin] cho một video bất kỳ."""
    frames = trake_service.get_event_span_keyframes(
        video_id=video_id, f_first=first_frame, f_last=last_frame, margin=margin
    )
    return {"ok": True, "video_id": video_id, "span_keyframes": frames}


@router.post("/index", tags=["indexing"])
@router.post("/api/index", tags=["indexing"])
@inject
async def index_frame(
    request: Request,
    mongo_repo: MongoMetadataRepository = Depends(Provide[Container.mongo_repo]),
    qdrant_store: QdrantVectorStore = Depends(Provide[Container.qdrant_store]),
) -> dict:
    """Nạp một khung hình đơn lẻ vào cả cơ sở dữ liệu MongoDB và Qdrant."""
    doc = await request.json() or {}
    idx = doc.get("idx") or doc.get("frame_id", 0)
    doc["idx"] = idx

    mongo_ok = mongo_repo.upsert_frame(doc)
    vec = doc.get("vector") or ([0.0] * 1024)
    qdrant_ok = qdrant_store.upsert_point(idx=idx, vector=vec, payload=doc)

    return {"ok": mongo_ok and qdrant_ok, "idx": idx, "point_id": str(idx)}


def _normalize_doc(d: dict[str, Any], idx_rank: int = 1) -> dict[str, Any]:
    """Chuẩn hóa dữ liệu trả về theo đúng định dạng khung hình hiển thị trên giao diện web."""
    idx = d.get("idx", 0)
    video_id = str(d.get("video_id") or d.get("L") or "")
    frame_id = int(d.get("frame_id") or idx)
    frame_stamp = d.get("frame_stamp")

    objs = d.get("objects") or []
    if isinstance(objs, str):
        objs = [x.strip() for x in objs.split(",") if x.strip()]

    colors = d.get("colors") or []
    if isinstance(colors, str):
        colors = [x.strip() for x in colors.split(",") if x.strip()]

    score = float(d.get("score", 1.0 / (idx_rank + 1)))

    # Thuộc tính Traffic Detection/Segmentation (chỉ có ở 298 video N-collection đã được
    # scripts/ingest_traffic_detections.py set_payload) - chỉ đính kèm bản tóm tắt nhẹ để hiển
    # thị badge nhanh trên KIS ("🚗 3"); danh sách bbox đầy đủ lấy lười qua GET /api/traffic/detail.
    traffic = None
    if d.get("has_traffic_data") or any(k in d for k in ("vehicle_count", "seg_road", "traffic_density_proxy")):
        traffic = {
            "vehicle_count": d.get("vehicle_count"),
            "det_car_count": d.get("det_car_count"),
            "det_person_count": d.get("det_person_count"),
            "seg_road": d.get("seg_road"),
            "seg_vehicle_ratio": d.get("seg_vehicle_ratio"),
            "traffic_density_proxy": d.get("traffic_density_proxy"),
        }

    return {
        "point_id": str(idx),
        "id": str(idx),
        "score": score,
        "video_id": video_id,
        "frame_id": frame_id,
        "payload": {
            "video_id": video_id,
            "frame_id": frame_id,
            "objects": objs,
            "colors": colors,
            "ocr_text": d.get("ocr_text") or d.get("text") or "",
            "asr_text": d.get("asr_text") or "",
            "text_description": d.get("text_description") or "",
            "video_url": d.get("video_url") or "",
            "frame_stamp": frame_stamp,
            "fps": d.get("fps", 25),
            "path": d.get("path") or "",
            "traffic": traffic,
        }
    }


# ─────────────────────────────────────────────────────────────────────────────
# Traffic Analytics (N-collection): browse/filter theo thuộc tính detection/segmentation.
# Dữ liệu được nạp bởi scripts/ingest_traffic_detections.py - xem docstring script đó và
# /root/.claude/plans/dreamy-cuddling-newt.md để biết bối cảnh đầy đủ.
# ─────────────────────────────────────────────────────────────────────────────
@router.post("/traffic/search", tags=["traffic"])
@router.post("/api/traffic/search", tags=["traffic"])
@inject
async def search_traffic(
    request: Request,
    qdrant_store: QdrantVectorStore = Depends(Provide[Container.qdrant_store]),
) -> dict:
    """Duyệt/lọc thuần theo thuộc tính traffic (không hợp nhất RRF với visual/OCR/ASR) - phục vụ
    lưới khung hình của tab Traffic Analytics."""
    data = await request.json() or {}
    traffic_filter = _resolve_traffic_filter(data.get("filters") or data.get("traffic_filter"))
    if not traffic_filter:
        return {"ok": False, "error": "Cần ít nhất 1 điều kiện lọc traffic (vd: min_car_count).", "count": 0, "results": []}

    video_id = data.get("video_id") or data.get("video_id_filter")
    k = int(data.get("top_k") or data.get("k") or 100)

    indices = qdrant_store.structured_filter_search(
        range_filters={f: (v, None) for f, v in traffic_filter.items()},
        video_id=video_id,
        k=k,
    )
    docs = qdrant_store.get_payload_by_indices(indices)
    results = [_normalize_doc(d, idx_rank=i + 1) for i, d in enumerate(docs[:k])]
    return {"ok": True, "count": len(results), "total": len(results), "data": {"results": results}, "results": results}


@router.get("/traffic/videos", tags=["traffic"])
@router.get("/api/traffic/videos", tags=["traffic"])
@inject
def list_traffic_videos(
    mongo_repo: MongoMetadataRepository = Depends(Provide[Container.mongo_repo]),
) -> dict:
    """Danh sách video_id thuộc N-collection hiện có dữ liệu traffic (để hiển thị bộ chọn video)."""
    video_ids = mongo_repo.list_traffic_video_ids()
    return {"ok": True, "video_ids": video_ids, "data": {"video_ids": video_ids}, "total": len(video_ids)}


@router.get("/traffic/stats", tags=["traffic"])
@router.get("/api/traffic/stats", tags=["traffic"])
@inject
def get_traffic_stats(
    video_id: str,
    mongo_repo: MongoMetadataRepository = Depends(Provide[Container.mongo_repo]),
) -> dict:
    """Chuỗi thời gian các chỉ số traffic (vehicle_count, traffic_density_proxy, ...) của 1 video -
    dùng vẽ biểu đồ mật độ phương tiện theo thời gian trên tab Traffic Analytics."""
    stats = mongo_repo.get_traffic_stats(video_id)
    return {"ok": True, "video_id": video_id, "count": len(stats), "data": {"stats": stats}, "stats": stats}


@router.get("/traffic/detail", tags=["traffic"])
@router.get("/api/traffic/detail", tags=["traffic"])
@inject
def get_traffic_detail(
    video_id: str,
    frame_id: int,
    mongo_repo: MongoMetadataRepository = Depends(Provide[Container.mongo_repo]),
) -> dict:
    """Chi tiết đầy đủ 1 frame (mọi det_<class>_count, seg_<class>, mảng 'detections' bbox) -
    dùng cho modal xem chi tiết bounding box + tỉ lệ phân vùng."""
    detail = mongo_repo.get_traffic_detail(video_id, frame_id)
    if detail is None:
        return {"ok": False, "error": f"Không tìm thấy dữ liệu traffic cho {video_id}/{frame_id}", "data": None}
    return {"ok": True, "video_id": video_id, "frame_id": frame_id, "data": detail}
