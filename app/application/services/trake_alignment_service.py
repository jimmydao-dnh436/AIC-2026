import logging
from typing import Optional, Any
import numpy as np

from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.embedding.encoders import JinaEncoder, translate_vi_to_en

logger = logging.getLogger(__name__)


class TRAKEAlignmentService:
    """Dịch vụ định vị video và căn chỉnh chuỗi sự kiện tuần tự theo thời gian cho bài toán TRAKE."""

    def __init__(self, qdrant_store: QdrantVectorStore, mongo_repo: MongoMetadataRepository):
        """Khởi tạo Qdrant store, MongoDB repo và mô hình mã hóa đặc trưng."""
        self.qdrant_store = qdrant_store
        self.mongo_repo = mongo_repo
        self.encoder = JinaEncoder()

    def process_trake(
        self,
        event_descriptions: list[str],
        overall_description: Optional[str] = None,
        top_k_videos: int = 5,
    ) -> dict[str, Any]:
        """Thực thi pipeline TRAKE 2 giai đoạn: Truy xuất video phù hợp nhất và căn chỉnh chuỗi khung hình."""
        if not event_descriptions:
            return {"ok": False, "error": "Danh sách sự kiện (event_descriptions) không được trống"}

        event_vectors = []
        translated_events = []
        for ev in event_descriptions:
            ev_en = translate_vi_to_en(ev.strip())
            translated_events.append(ev_en)
            vec = self.encoder.encode_text([ev_en])[0]
            event_vectors.append(vec.tolist())

        video_event_scores: dict[str, list[list[tuple[int, float]]]] = {}
        all_video_candidates = set()
        for ev_idx, ev_vec in enumerate(event_vectors):
            matches = self.qdrant_store.vector_search(query_vector=ev_vec, k=100)
            matched_indices = [idx for idx, _ in matches]
            docs = self.mongo_repo.get_by_indices(matched_indices)
            doc_map = {d["idx"]: d for d in docs}

            for idx, score in matches:
                d = doc_map.get(idx)
                if not d:
                    continue
                v_id = d.get("video_id") or d.get("L")
                if not v_id:
                    continue
                all_video_candidates.add(v_id)
                if v_id not in video_event_scores:
                    video_event_scores[v_id] = [[] for _ in range(len(event_descriptions))]
                video_event_scores[v_id][ev_idx].append((idx, score))

        video_rankings = []
        for v_id, ev_lists in video_event_scores.items():
            matched_event_count = sum(1 for lst in ev_lists if len(lst) > 0)
            coverage_ratio = matched_event_count / len(event_descriptions)
            avg_score = sum(max([s for _, s in lst], default=0.0) for lst in ev_lists) / len(event_descriptions)
            total_video_score = (coverage_ratio * 0.6) + (avg_score * 0.4)
            video_rankings.append({
                "video_id": v_id,
                "score": total_video_score,
                "coverage": coverage_ratio,
                "matched_events": matched_event_count,
            })

        video_rankings.sort(key=lambda x: x["score"], reverse=True)

        if not video_rankings:
            return {"ok": False, "error": "Không tìm thấy video phù hợp trong cơ sở dữ liệu"}

        best_video = video_rankings[0]["video_id"]
        video_frames = self.mongo_repo.get_by_video_id(best_video)
        if not video_frames:
            indices = self.mongo_repo.fuzzy_search(video_id=best_video, k=5000)
            video_frames = self.mongo_repo.get_by_indices(indices)

        video_frames.sort(key=lambda d: d.get("frame_stamp") or d.get("frame_id") or d.get("idx", 0))

        aligned_events = self._align_semantic_keyframes(
            video_frames=video_frames,
            event_vectors=event_vectors,
            event_descriptions=event_descriptions,
        )

        return {
            "ok": True,
            "stage1_retrieval": {
                "selected_video_id": best_video,
                "candidate_videos": video_rankings[:top_k_videos],
            },
            "stage2_alignment": {
                "video_id": best_video,
                "total_events": len(event_descriptions),
                "aligned_events": aligned_events,
            },
            "submission": {
                "video_id": best_video,
                "frame_sequence": [ev["frame_id"] for ev in aligned_events],
                "submission_code": f"TR-{best_video}-" + ",".join(str(ev["frame_id"]) for ev in aligned_events),
            }
        }

    def _align_semantic_keyframes(
        self,
        video_frames: list[dict[str, Any]],
        event_vectors: list[list[float]],
        event_descriptions: list[str],
    ) -> list[dict[str, Any]]:
        """Căn chỉnh từng sự kiện với một khung hình tối ưu thỏa mãn điều kiện thứ tự thời gian tăng dần."""
        if not video_frames:
            return []

        num_frames = len(video_frames)
        num_events = len(event_vectors)
        sim_matrix = np.zeros((num_events, num_frames), dtype=np.float32)

        for j, f_doc in enumerate(video_frames):
            idx = f_doc.get("idx")
            f_vec = self.qdrant_store.get_vector_by_idx(idx) if idx is not None else None
            if f_vec is not None:
                f_vec_arr = np.asarray(f_vec, dtype=np.float32)
                for i, ev_vec in enumerate(event_vectors):
                    ev_arr = np.asarray(ev_vec, dtype=np.float32)
                    sim_matrix[i, j] = float(np.dot(ev_arr, f_vec_arr))
            else:
                for i, ev_desc in enumerate(event_descriptions):
                    t_doc = f"{f_doc.get('ocr_text', '')} {f_doc.get('text', '')}"
                    if any(w in t_doc.lower() for w in ev_desc.lower().split() if len(w) > 2):
                        sim_matrix[i, j] = 0.5

        selected_frame_indices = []
        last_j = -1
        step = max(1, num_frames // num_events)

        for i in range(num_events):
            start_j = last_j + 1
            end_j = num_frames - (num_events - 1 - i)
            if start_j >= end_j or start_j >= num_frames:
                chosen_j = min(num_frames - 1, (i * step) % num_frames)
            else:
                best_sub_j = int(np.argmax(sim_matrix[i, start_j:end_j]))
                chosen_j = start_j + best_sub_j

            selected_frame_indices.append(chosen_j)
            last_j = chosen_j

        results = []
        for i, j in enumerate(selected_frame_indices):
            f_doc = video_frames[j]
            stamp = f_doc.get("frame_stamp") or 0.0
            results.append({
                "event_index": i + 1,
                "event_description": event_descriptions[i],
                "frame_id": f_doc.get("frame_id", 0),
                "frame_stamp": stamp,
                "timestamp_ms": int(stamp * 1000),
                "similarity_score": float(sim_matrix[i, j]),
                "ocr_text": f_doc.get("ocr_text", ""),
                "path": f_doc.get("path", ""),
                "video_url": f_doc.get("video_url", ""),
            })

        return results
