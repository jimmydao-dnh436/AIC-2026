import os
import logging
from typing import Optional, Any
from itertools import product
from math import prod
import numpy as np

from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.embedding.encoders import (
    get_encoder,
    translate_vi_to_en,
    augment_query,
)

logger = logging.getLogger(__name__)


def dp_align(sim: np.ndarray) -> tuple[float, list[int]]:
    """
    Thuật toán Viterbi Dynamic Programming với Prefix-Max:
    Tìm chuỗi khoảnh khắc đơn điệu nghiêm ngặt t_1 < t_2 < ... < t_N cực đại hóa tổng Cosine Similarity.
    sim: shape [N, T] (N sự kiện, T keyframes theo thời gian).
    """
    N, T = sim.shape
    if T < N or T == 0 or N == 0:
        return -1e9, []

    dp = np.full((N, T), -1e9, dtype=np.float32)
    back = np.zeros((N, T), dtype=np.int32)

    dp[0] = sim[0]
    for j in range(1, N):
        best_val, best_t = -1e9, 0
        for t in range(T):
            if t > 0 and dp[j - 1][t - 1] > best_val:
                best_val, best_t = dp[j - 1][t - 1], t - 1
            dp[j][t] = sim[j][t] + best_val
            back[j][t] = best_t

    t = int(np.argmax(dp[N - 1]))
    score = float(dp[N - 1][t])
    if score <= -1e8:
        return -1e9, []

    path = [t]
    for j in range(N - 1, 0, -1):
        t = int(back[j][t])
        path.append(t)

    return score, path[::-1]


def build_submission(
    video_id: str,
    cands: list[list[int]],
    probs: list[list[float]],
    max_sub: int = 100,
    min_gap: int = 15,
) -> list[dict[str, Any]]:
    """
    Sinh danh sách tối đa 100 câu nộp bài dạng Portfolio từ tích Descartes các ứng viên sau NMS.
    Format nộp chuẩn BTC: <video_id>, <f_1>, <f_2>, ..., <f_N>
    """
    def nms(fs: list[int], ps: list[float]) -> list[tuple[int, float]]:
        keep = []
        for f, p in sorted(zip(fs, ps), key=lambda x: -x[1]):
            if all(abs(f - g) >= min_gap for g, _ in keep):
                keep.append((f, p))
        return keep

    kept = [nms(cands[j], probs[j]) for j in range(len(cands))]
    grids = [[f for f, _ in k] for k in kept]
    pmap = [dict(k) for k in kept]

    combos = []
    for c in product(*grids):
        # Ràng buộc đơn điệu nghiêm ngặt: c[0] < c[1] < ... < c[N-1]
        if all(c[i] < c[i + 1] for i in range(len(c) - 1)):
            p_val = prod(pmap[i].get(c[i], 0.01) for i in range(len(c)))
            combos.append((c, p_val))

    combos.sort(key=lambda x: -x[1])

    submissions = []
    for c, conf in combos[:max_sub]:
        sub_str = f"{video_id}, {', '.join(str(f) for f in c)}"
        submissions.append({
            "video_id": video_id,
            "frames": list(c),
            "submission_code": sub_str,
            "confidence_score": round(float(conf), 6),
        })

    return submissions


class TRAKEAlignmentService:
    """
    Hệ thống TRAKE 3 Tầng & Temporal Search chuẩn Quy chế AI Challenge 2026.
    - Tầng 1: Video Retrieval qua DP Score trên ma trận vector Qdrant.
    - Tầng 2: Coarse Temporal Alignment với Viterbi DP.
    - Tầng 3: Frame-Level Fine-Tuning & Temporal Window Expansion.
    - Portfolio Generator: Sinh 100 câu nộp chuẩn BTC <video_id>, f1, f2, f3, f4.
    """

    def __init__(self, qdrant_store: QdrantVectorStore, mongo_repo: MongoMetadataRepository):
        self.qdrant_store = qdrant_store
        self.mongo_repo = mongo_repo
        self.active_model = (os.getenv("ACTIVE_MODEL", "jina") or "jina").strip().lower()
        self.encoder = get_encoder(self.active_model)

    def process_trake(
        self,
        event_descriptions: list[str],
        overall_description: Optional[str] = None,
        top_k_videos: int = 5,
        max_submissions: int = 100,
    ) -> dict[str, Any]:
        """Quy trình thực thi TRAKE 3 Tầng hoàn chỉnh."""
        if not event_descriptions:
            return {"ok": False, "error": "Danh sách sự kiện không được để trống"}

        num_events = len(event_descriptions)
        event_texts_en = [translate_vi_to_en(ev.strip()) for ev in event_descriptions]

        # 1. Mã hóa N sự kiện thành ma trận [N, D] đã chuẩn hóa L2
        ev_matrix = self.encoder.encode_text(event_texts_en)  # [N, D]

        # 2. TẦNG 1 + 2: GOM VIDEO ỨNG VIÊN & VITERBI DP ALIGNMENT
        target_vector_name = "clip" if ev_matrix.shape[1] == 1280 else "jina"
        candidate_video_scores = {}

        for ev_idx in range(num_events):
            ev_vec = ev_matrix[ev_idx].tolist()
            res = self.qdrant_store.vector_search(
                query_vector=ev_vec,
                k=30,
                model_name=target_vector_name
            )
            idx_list = [idx for idx, _ in res]
            docs = self.mongo_repo.get_by_indices(idx_list)
            for d in docs:
                v_id = d.get("video_id") or d.get("L")
                if v_id:
                    candidate_video_scores[v_id] = candidate_video_scores.get(v_id, 0.0) + 1.0

        if not candidate_video_scores:
            return {"ok": False, "error": "Không tìm thấy video ứng viên phù hợp trong cơ sở dữ liệu"}

        # Lấy Top 8 video ứng viên có nhiều lượt xuất hiện nhất để căn chỉnh Viterbi DP siêu tốc
        candidate_video_ids = [vid for vid, _ in sorted(candidate_video_scores.items(), key=lambda x: x[1], reverse=True)[:8]]

        ranked_videos = []
        video_matrices_cache = {}

        for vid in candidate_video_ids:
            frame_ids, orders, payloads, V = self.qdrant_store.video_matrix(vid, using=target_vector_name)
            if len(frame_ids) < num_events or V.shape[0] < num_events:
                continue

            sim = ev_matrix @ V.T  # [N, T] Cosine Similarity Matrix
            dp_score, dp_path = dp_align(sim)
            if dp_score > -1e8 and len(dp_path) == num_events:
                ranked_videos.append({
                    "video_id": vid,
                    "score": round(float(dp_score), 4),
                    "coverage": 1.0,
                    "frame_ids": [frame_ids[t] for t in dp_path],
                    "payloads": [payloads[t] for t in dp_path],
                    "sim_matrix": sim,
                    "dp_path": dp_path,
                })
                video_matrices_cache[vid] = (frame_ids, orders, payloads, V)

        if not ranked_videos:
            return {"ok": False, "error": "Không tìm thấy chuỗi khung hình thỏa mãn tính đơn điệu thời gian"}

        ranked_videos.sort(key=lambda x: x["score"], reverse=True)
        top1_cand = ranked_videos[0]
        selected_vid = top1_cand["video_id"]

        # 3. TẦNG 3: TINH CHỈNH KHUNG HÌNH (SEMANTIC FRAME REFINEMENT)
        # Thu thập top-k ứng viên cho từng event quanh coarse frame để sinh biến thể Portfolio
        all_event_cands = []
        all_event_probs = []

        top1_fids, top1_orders, top1_payloads, top1_V = video_matrices_cache[selected_vid]
        top1_sim = top1_cand["sim_matrix"]  # [N, T]

        for j in range(num_events):
            event_scores = top1_sim[j]  # [T]
            # Lấy top-5 keyframe tốt nhất cho event j trong cùng video
            top_t_indices = np.argsort(-event_scores)[:5]
            cand_fids = [top1_fids[t] for t in top_t_indices]
            cand_scores = [float(event_scores[t]) for t in top_t_indices]

            # Bổ sung các frame lân cận ±5 frame để bao phủ cửa sổ <10 của BTC
            expanded_fids = []
            expanded_scores = []
            for f, s in zip(cand_fids, cand_scores):
                expanded_fids.append(f)
                expanded_scores.append(s)
                # Thêm biến thể vi mô lân cận
                for offset in [-3, 3]:
                    if f + offset > 0:
                        expanded_fids.append(f + offset)
                        expanded_scores.append(s * 0.96)

            all_event_cands.append(expanded_fids)
            all_event_probs.append(expanded_scores)

        # 4. SINH BÀI NỘP PORTFOLIO (TỐI ƯU HÓA R@k)
        primary_submissions = build_submission(
            video_id=selected_vid,
            cands=all_event_cands,
            probs=all_event_probs,
            max_sub=max_submissions,
            min_gap=10
        )

        # Phân bổ đa video nếu có video ứng viên thứ 2 có điểm cạnh tranh
        all_submissions = list(primary_submissions)
        if len(ranked_videos) > 1 and len(all_submissions) < max_submissions:
            top2_cand = ranked_videos[1]
            top2_vid = top2_cand["video_id"]
            if top2_vid in video_matrices_cache:
                t2_fids, _, _, _ = video_matrices_cache[top2_vid]
                t2_sim = top2_cand["sim_matrix"]
                t2_cands = []
                t2_probs = []
                for j in range(num_events):
                    t_idx = np.argsort(-t2_sim[j])[:4]
                    t2_cands.append([t2_fids[t] for t in t_idx])
                    t2_probs.append([float(t2_sim[j][t]) for t in t_idx])
                secondary_subs = build_submission(
                    video_id=top2_vid,
                    cands=t2_cands,
                    probs=t2_probs,
                    max_sub=max_submissions - len(all_submissions),
                    min_gap=10
                )
                all_submissions.extend(secondary_subs)

        # 5. ĐỊNH DẠNG KẾT QUẢ ĐẦU RA CHO GIAO DIỆN & SUBMISSION
        aligned_events_ui = []
        for j in range(num_events):
            p = top1_cand["payloads"][j] if j < len(top1_cand["payloads"]) else {}
            f_id = top1_cand["frame_ids"][j]
            t_sec = p.get("frame_stamp", 0.0)
            score_j = float(top1_sim[j][top1_cand["dp_path"][j]]) if j < len(top1_cand["dp_path"]) else 0.5
            aligned_events_ui.append({
                "point_id": f"trake_ev_{j + 1}",
                "event_index": j + 1,
                "event_description": event_descriptions[j],
                "frame_id": f_id,
                "frame_stamp": round(t_sec, 2),
                "timestamp_ms": int(t_sec * 1000),
                "score": round(score_j, 4),
                "similarity_score": round(score_j, 4),
                "video_id": selected_vid,
                "path": p.get("path", ""),
                "video_url": p.get("video_url", ""),
                "ocr_text": p.get("ocr_text", ""),
                "fps": p.get("fps", 25.0),
            })

        # Mã nộp bài chính thức chuẩn BTC: <video_id>, <f_1>, <f_2>, ..., <f_N>
        official_submission_code = f"{selected_vid}, {', '.join(str(ev['frame_id']) for ev in aligned_events_ui)}"

        return {
            "ok": True,
            "stage1_retrieval": {
                "selected_video_id": selected_vid,
                "candidate_videos": [
                    {"video_id": r["video_id"], "score": r["score"], "coverage": r["coverage"]}
                    for r in ranked_videos[:top_k_videos]
                ],
            },
            "stage2_alignment": {
                "aligned_events": aligned_events_ui,
            },
            "submission": {
                "video_id": selected_vid,
                "submission_code": official_submission_code,
                "portfolio_strategy": f"Allocated {len(primary_submissions)} slots for {selected_vid}" + (f" and {len(all_submissions) - len(primary_submissions)} slots for {ranked_videos[1]['video_id']}" if len(ranked_videos) > 1 else ""),
                "all_submissions": all_submissions[:max_submissions],
            },
        }

    def temporal_neighbors(self, video_id: str, keyframe_order: int, window: int = 10) -> list[dict]:
        """Xem lân cận ±N keyframe quanh 1 frame theo keyframe_order."""
        return self.qdrant_store.temporal_neighbors(video_id=video_id, keyframe_order=keyframe_order, window=window)

    def temporal_rerank(self, q1: str, q2: str, k: int = 200, wd_frames: int = 300) -> list[int]:
        """Rerank chuỗi 2 mệnh đề A rồi sau đó B theo thứ tự thời gian frame_id trong cùng video."""
        q1_vec = self.encoder.encode_text([translate_vi_to_en(q1)])[0].tolist()
        q2_vec = self.encoder.encode_text([translate_vi_to_en(q2)])[0].tolist()
        target_vec = "clip" if len(q1_vec) == 1280 else "jina"

        r1 = self.qdrant_store.vector_search(query_vector=q1_vec, k=k, model_name=target_vec)
        r2 = self.qdrant_store.vector_search(query_vector=q2_vec, k=k, model_name=target_vec)

        r1_docs = self.mongo_repo.get_by_indices([idx for idx, _ in r1])
        r2_docs = self.mongo_repo.get_by_indices([idx for idx, _ in r2])
        r1_map = {d["idx"]: d for d in r1_docs}
        r2_map = {d["idx"]: d for d in r2_docs}

        by_vid2 = {}
        for idx, sc in r2:
            d = r2_map.get(idx)
            if d:
                by_vid2.setdefault(d.get("video_id"), []).append((d.get("frame_id", 0), sc))

        out = []
        for i, (idx, sc1) in enumerate(r1):
            s = 1.0 / (60.0 + i)
            d1 = r1_map.get(idx)
            if d1:
                vid, f1 = d1.get("video_id"), d1.get("frame_id", 0)
                for f2, sc2 in by_vid2.get(vid, []):
                    if 0 < f2 - f1 <= wd_frames:
                        s += sc2
                        break
            out.append((idx, s))

        out.sort(key=lambda x: x[1], reverse=True)
        return [idx for idx, _ in out]
