import logging
from typing import Optional, Any
from itertools import product
from math import prod
import numpy as np

from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.embedding.encoders import (
    JinaEncoder,
    BEiT3Encoder,
    ClipEncoder,
    translate_vi_to_en,
    augment_query,
)

logger = logging.getLogger(__name__)


class TRAKEAlignmentService:
    """
    Dịch vụ định vị video và căn chỉnh chuỗi sự kiện tuần tự theo thời gian cho bài toán TRAKE.
    Áp dụng kiến trúc SOTA: Multimodal Embedding Fusion (Jina + BEiT-3 + CLIP), Viterbi DP alignment,
    ràng buộc đơn điệu + NMS thời gian, và chiến lược phân bổ đa Video (Multi-Video Portfolio) cho 100 câu nộp.
    """

    def __init__(self, qdrant_store: QdrantVectorStore, mongo_repo: MongoMetadataRepository):
        """Khởi tạo Qdrant store, MongoDB repo và 3 mô hình mã hóa đặc trưng multimodal."""
        self.qdrant_store = qdrant_store
        self.mongo_repo = mongo_repo
        self.jina_encoder = JinaEncoder()
        self.beit3_encoder = BEiT3Encoder()
        self.clip_encoder = ClipEncoder()

    def process_trake(
        self,
        event_descriptions: list[str],
        overall_description: Optional[str] = None,
        top_k_videos: int = 5,
        max_submissions: int = 100,
    ) -> dict[str, Any]:
        """
        Thực thi pipeline TRAKE hoàn chỉnh 4 giai đoạn:
        1. Multimodal Query Augmentation & Multi-Vector Search (Jina + BEiT3 + CLIP).
        2. Stage 1 Retrieval: Chọn video ứng viên qua thuật toán Viterbi DP Alignment.
        3. Stage 2 Alignment: Căn chỉnh chuỗi khung hình đơn điệu theo thời gian với soft gap penalty.
        4. Stage 3 Submission: Tổ hợp Descartes, NMS thời gian và phân bổ đa video (Multi-Video Portfolio).
        """
        if not event_descriptions:
            return {"ok": False, "error": "Danh sách sự kiện (event_descriptions) không được trống"}

        num_events = len(event_descriptions)
        translated_events = []
        multimodal_event_vecs = []

        for ev in event_descriptions:
            ev_clean = ev.strip()
            ev_en = translate_vi_to_en(ev_clean)
            translated_events.append(ev_en)

            # Mã hóa vector với cả 3 mô hình: Jina (1024d), BEiT-3 (1024d), CLIP (1280d)
            jina_v = self.jina_encoder.encode_text([ev_en])[0].tolist()
            beit_v = self.beit3_encoder.encode_text([ev_en])[0].tolist()
            clip_v = self.clip_encoder.encode_text([ev_en])[0].tolist()

            multimodal_event_vecs.append({
                "jina": jina_v,
                "beit3": beit_v,
                "clip": clip_v,
            })

        # ── GIAI ĐOẠN 1: QUY GOM VIDEO ỨNG VIÊN & TÍNH VITERBI DP SCORE ─────────────
        video_event_scores: dict[str, list[dict[int, float]]] = {}

        for ev_idx, ev_vec_dict in enumerate(multimodal_event_vecs):
            # Truy vấn trên cả 3 Named Vectors của Qdrant
            matches_jina = self.qdrant_store.vector_search(query_vector=ev_vec_dict["jina"], k=100, model_name="jina")
            matches_beit = self.qdrant_store.vector_search(query_vector=ev_vec_dict["beit3"], k=100, model_name="beit3")
            matches_clip = self.qdrant_store.vector_search(query_vector=ev_vec_dict["clip"], k=100, model_name="clip")

            # Dung hợp điểm bằng trọng số Late Fusion (Jina 50%, BEiT-3 30%, CLIP 20%)
            fused_matches: dict[int, float] = {}
            for idx, sc in matches_jina:
                fused_matches[idx] = fused_matches.get(idx, 0.0) + sc * 0.50
            for idx, sc in matches_beit:
                fused_matches[idx] = fused_matches.get(idx, 0.0) + sc * 0.30
            for idx, sc in matches_clip:
                fused_matches[idx] = fused_matches.get(idx, 0.0) + sc * 0.20

            # Lấy thông tin metadata từ MongoDB để map idx -> video_id
            matched_indices = list(fused_matches.keys())
            docs = self.mongo_repo.get_by_indices(matched_indices)
            doc_map = {d["idx"]: d for d in docs}

            for idx, score in fused_matches.items():
                d = doc_map.get(idx)
                if not d:
                    continue
                v_id = d.get("video_id") or d.get("L")
                if not v_id:
                    continue
                if v_id not in video_event_scores:
                    video_event_scores[v_id] = [{} for _ in range(num_events)]
                video_event_scores[v_id][ev_idx][idx] = max(video_event_scores[v_id][ev_idx].get(idx, 0.0), score)

        # Đánh giá Viterbi DP Score cho từng video ứng viên
        video_rankings = []
        video_matrices = {}

        for v_id in video_event_scores.keys():
            video_frames = self.mongo_repo.get_by_video_id(v_id)
            if not video_frames:
                indices = self.mongo_repo.fuzzy_search(video_id=v_id, k=5000)
                video_frames = self.mongo_repo.get_by_indices(indices)

            if len(video_frames) < num_events:
                continue

            video_frames.sort(key=lambda d: d.get("frame_stamp") or d.get("frame_id") or d.get("idx", 0))
            sim_matrix = self._build_similarity_matrix(video_frames, multimodal_event_vecs, event_descriptions)
            
            dp_score, dp_path = self._viterbi_dp_align(sim_matrix)
            matched_events_count = sum(1 for row in sim_matrix if np.max(row) > 0.1)
            coverage = matched_events_count / num_events

            video_rankings.append({
                "video_id": v_id,
                "score": dp_score,
                "coverage": coverage,
                "matched_events": matched_events_count,
                "dp_path": dp_path,
                "video_frames": video_frames,
                "sim_matrix": sim_matrix,
            })

        video_rankings.sort(key=lambda x: x["score"], reverse=True)

        if not video_rankings:
            return {"ok": False, "error": "Không tìm thấy video ứng viên phù hợp trong cơ sở dữ liệu"}

        # ── GIAI ĐOẠN 2 & 3: CĂN CHỈNH VITERBI & PHÂN BỔ ĐA VIDEO (PORTFOLIO ALLOCATION) ───
        top1_vid = video_rankings[0]
        top2_vid = video_rankings[1] if len(video_rankings) > 1 else None

        # Kiểm tra khoảng chênh lệch điểm giữa Top 1 và Top 2
        is_top1_dominant = True
        if top2_vid and top1_vid["score"] > 0:
            margin = (top1_vid["score"] - top2_vid["score"]) / abs(top1_vid["score"])
            if margin < 0.15:
                is_top1_dominant = False

        # Phân bổ slot nộp bài
        top1_slots = max_submissions if is_top1_dominant or not top2_vid else 70
        top2_slots = 0 if is_top1_dominant or not top2_vid else 30

        submissions_list = []
        
        # Tạo danh sách câu nộp từ Top 1 Video
        top1_combos = self._build_video_submissions(top1_vid["video_id"], top1_vid["video_frames"], top1_vid["sim_matrix"], top1_vid["dp_path"], limit=top1_slots)
        submissions_list.extend(top1_combos)

        # Nếu điểm gần nhau: Tạo thêm 30 câu bảo hiểm từ Top 2 Video (cho các mốc R@50, R@100)
        if top2_slots > 0 and top2_vid:
            top2_combos = self._build_video_submissions(top2_vid["video_id"], top2_vid["video_frames"], top2_vid["sim_matrix"], top2_vid["dp_path"], limit=top2_slots)
            submissions_list.extend(top2_combos)

        # Format danh sách aligned events cho câu trả lời tốt nhất (Top 1 Argmax)
        best_aligned_events = self._format_aligned_events(top1_vid["video_frames"], top1_vid["sim_matrix"], top1_vid["dp_path"], event_descriptions)
        best_submission_code = f"TR-{top1_vid['video_id']}-" + ",".join(str(ev["frame_id"]) for ev in best_aligned_events)

        return {
            "ok": True,
            "stage1_retrieval": {
                "selected_video_id": top1_vid["video_id"],
                "is_top1_dominant": is_top1_dominant,
                "candidate_videos": [
                    {
                        "video_id": v["video_id"],
                        "score": round(v["score"], 4),
                        "coverage": round(v["coverage"], 2),
                        "matched_events": v["matched_events"],
                    }
                    for v in video_rankings[:top_k_videos]
                ],
            },
            "stage2_alignment": {
                "video_id": top1_vid["video_id"],
                "total_events": num_events,
                "aligned_events": best_aligned_events,
            },
            "submission": {
                "video_id": top1_vid["video_id"],
                "frame_sequence": [ev["frame_id"] for ev in best_aligned_events],
                "submission_code": best_submission_code,
                "total_generated_submissions": len(submissions_list),
                "portfolio_strategy": f"Allocated {len(top1_combos)} slots for {top1_vid['video_id']}" + (f" and {len(submissions_list) - len(top1_combos)} slots for {top2_vid['video_id']}" if top2_slots > 0 and top2_vid else ""),
                "all_submissions": submissions_list,
            }
        }

    def _build_similarity_matrix(
        self,
        video_frames: list[dict[str, Any]],
        multimodal_event_vecs: list[dict[str, list[float]]],
        event_descriptions: list[str],
    ) -> np.ndarray:
        """Xây dựng ma trận Cosine Similarity [N, T] giữa N events và T keyframes của video."""
        num_events = len(multimodal_event_vecs)
        num_frames = len(video_frames)
        sim_matrix = np.zeros((num_events, num_frames), dtype=np.float32)

        for j, f_doc in enumerate(video_frames):
            idx = f_doc.get("idx")
            f_vec_jina = self.qdrant_store.get_vector_by_idx(idx, model_name="jina") if idx is not None else None
            f_vec_beit = self.qdrant_store.get_vector_by_idx(idx, model_name="beit3") if idx is not None else None
            f_vec_clip = self.qdrant_store.get_vector_by_idx(idx, model_name="clip") if idx is not None else None

            for i in range(num_events):
                sc = 0.0
                if f_vec_jina is not None:
                    sc += 0.50 * float(np.dot(multimodal_event_vecs[i]["jina"], f_vec_jina))
                if f_vec_beit is not None:
                    sc += 0.30 * float(np.dot(multimodal_event_vecs[i]["beit3"], f_vec_beit))
                if f_vec_clip is not None:
                    sc += 0.20 * float(np.dot(multimodal_event_vecs[i]["clip"], f_vec_clip))

                # Thưởng điểm nếu OCR/ASR khớp với từ khóa trong event
                t_doc = f"{f_doc.get('ocr_text', '')} {f_doc.get('text', '')}".lower()
                if t_doc.strip():
                    words = [w for w in event_descriptions[i].lower().split() if len(w) > 2]
                    matches_cnt = sum(1 for w in words if w in t_doc)
                    if matches_cnt > 0:
                        sc += 0.15 * (matches_cnt / max(1, len(words)))

                sim_matrix[i, j] = sc

        return sim_matrix

    def _viterbi_dp_align(self, sim_matrix: np.ndarray) -> tuple[float, list[int]]:
        """
        Thuật toán Quy hoạch động Viterbi căn chỉnh chuỗi sự kiện t_1 < t_2 < ... < t_N đơn điệu theo thời gian.
        Có bổ sung Soft Time-Gap Penalty để tránh việc các event bị dồn cục hoặc quá xa nhau.
        """
        N, T = sim_matrix.shape
        if T < N:
            return -1e9, list(range(min(N, T))) + [T - 1] * max(0, N - T)

        dp = np.full((N, T), -1e9, dtype=np.float32)
        back = np.zeros((N, T), dtype=np.int32)

        dp[0] = sim_matrix[0]

        for i in range(1, N):
            for t in range(i, T):
                prev_cands = dp[i - 1, i - 1 : t]
                if len(prev_cands) == 0:
                    continue

                gaps = t - np.arange(i - 1, t)
                # Phạt nhẹ nếu khoảng cách < 2 frame hoặc quá xa > 300 frame
                penalties = np.where(gaps < 2, 0.25, 0.0) + np.where(gaps > 300, 0.10, 0.0)
                scores = prev_cands - penalties

                best_local_idx = int(np.argmax(scores))
                dp[i, t] = sim_matrix[i, t] + float(scores[best_local_idx])
                back[i, t] = (i - 1) + best_local_idx

        best_last_t = int(np.argmax(dp[N - 1]))
        best_score = float(dp[N - 1, best_last_t])

        path = [best_last_t]
        curr_t = best_last_t
        for i in range(N - 1, 0, -1):
            curr_t = int(back[i, curr_t])
            path.append(curr_t)

        return best_score, path[::-1]

    def _build_video_submissions(
        self,
        video_id: str,
        video_frames: list[dict[str, Any]],
        sim_matrix: np.ndarray,
        dp_path: list[int],
        limit: int = 100,
        min_frame_gap: int = 5,
    ) -> list[dict[str, Any]]:
        """
        Sinh danh sách các câu nộp bài dạng tổ hợp Cartesian từ Top-3 ứng viên mỗi event,
        lọc bằng NMS thời gian và thứ tự đơn điệu tăng dần.
        """
        N, T = sim_matrix.shape
        event_candidates = []

        for i in range(N):
            center_t = dp_path[i]
            window_lo = max(0, center_t - 5)
            window_hi = min(T, center_t + 6)
            
            sub_scores = sim_matrix[i, window_lo:window_hi]
            top_local_indices = np.argsort(-sub_scores)[:3]

            cands = []
            for loc_idx in top_local_indices:
                t_idx = window_lo + int(loc_idx)
                f_doc = video_frames[t_idx]
                f_id = f_doc.get("frame_id", t_idx)
                sc = max(0.01, float(sim_matrix[i, t_idx]))
                cands.append((f_id, sc, t_idx))

            # Loại trùng frame_id
            unique_cands = {}
            for fid, sc, tidx in cands:
                if fid not in unique_cands or sc > unique_cands[fid][0]:
                    unique_cands[fid] = (sc, tidx)

            event_candidates.append([(fid, sc) for fid, (sc, _) in unique_cands.items()])

        # Tích Descartes (Cartesian product)
        all_combos = []
        for combo in product(*event_candidates):
            frame_seq = [item[0] for item in combo]
            scores = [item[1] for item in combo]

            # Kiểm tra thứ tự tăng dần ngặt: f_0 < f_1 < ... < f_{N-1}
            is_strictly_monotonic = all(frame_seq[k] < frame_seq[k + 1] for k in range(N - 1))
            if not is_strictly_monotonic:
                continue

            # Kiểm tra NMS gap tối thiểu giữa các frame
            is_valid_gap = all(frame_seq[k + 1] - frame_seq[k] >= min_frame_gap for k in range(N - 1))
            if not is_valid_gap:
                continue

            joint_prob = prod(scores)
            all_combos.append((frame_seq, joint_prob))

        all_combos.sort(key=lambda x: x[1], reverse=True)

        results = []
        for frame_seq, prob in all_combos[:limit]:
            seq_str = ",".join(str(f) for f in frame_seq)
            results.append({
                "video_id": video_id,
                "frame_sequence": frame_seq,
                "submission_code": f"TR-{video_id}-{seq_str}",
                "confidence_score": round(prob, 6),
            })

        return results

    def _format_aligned_events(
        self,
        video_frames: list[dict[str, Any]],
        sim_matrix: np.ndarray,
        dp_path: list[int],
        event_descriptions: list[str],
    ) -> list[dict[str, Any]]:
        """Định dạng kết quả căn chỉnh chuỗi sự kiện phục vụ hiển thị UI."""
        results = []
        for i, t_idx in enumerate(dp_path):
            f_doc = video_frames[t_idx]
            stamp = f_doc.get("frame_stamp") or 0.0
            results.append({
                "event_index": i + 1,
                "event_description": event_descriptions[i],
                "frame_id": f_doc.get("frame_id", t_idx),
                "frame_stamp": stamp,
                "timestamp_ms": int(stamp * 1000),
                "similarity_score": float(sim_matrix[i, t_idx]),
                "ocr_text": f_doc.get("ocr_text", ""),
                "path": f_doc.get("path", ""),
                "video_url": f_doc.get("video_url", ""),
            })
        return results
