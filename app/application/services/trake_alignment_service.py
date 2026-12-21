"""
trake_alignment_service.py — TRAKE 3-Tầng chuẩn AIC 2026 & TRAKE_TEMPORAL_README.md

Luồng:
  Tầng 1: Group-by video_id gom ứng viên (spec §2.3), fallback vector_search+MongoDB.
  Tầng 2: Viterbi DP Alignment — coarse frames (spec §2.2).
  Tầng 3: Temporal-Neighbor Refinement — rescore keyframe lân cận thực từ Qdrant,
           giữ ràng buộc đơn điệu prev_fine < fine_j (spec §2.4).
  Portfolio: NMS(min_gap≥15) + Cartesian + monotone filter, max 100 submissions (spec §3).
"""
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
    translate_events_batch,
    augment_query,
)

logger = logging.getLogger(__name__)


from collections import deque

# ---------------------------------------------------------------------------
# dp_align — DANTE Temporal Event Alignment (Paper §3.5, Eq. 9)
# DP[i, t] = S[i, t] + max_{\tau < t} (DP[i - 1, \tau] - \lambda(t - \tau))
# Running prefix-maximum / sliding-window deque reduces complexity to O(NT).
# ---------------------------------------------------------------------------
def dp_align(
    sim: np.ndarray,
    timestamps: Optional[list[float]] = None,
    max_adjacent_gap: float = 240.0,
    max_total_span: float = 360.0,
    lam: float = 0.02 / 60.0,
) -> tuple[float, list[int]]:
    r"""
    DANTE Temporal Event Alignment (Paper §3.5, Eq. 9):
        DP[i, t] = S[i, t] + max_{\tau < t} (DP[i - 1, \tau] - \lambda(t - \tau))
    Sử dụng running prefix-maximum (sliding-window deque khi có ràng buộc thời gian)
    để giảm độ phức tạp chuyển trạng thái xuống O(NT).
    """
    N, T = sim.shape
    if T < N or T == 0 or N == 0:
        return -1e9, []

    use_time_filter = timestamps is not None and len(timestamps) == T

    dp = np.full((N, T), -1e9, dtype=np.float32)
    back = np.zeros((N, T), dtype=np.int32)
    dp[0] = sim[0]

    for j in range(1, N):
        if use_time_filter:
            # Monotonic deque duy trì max_{tau < t} (DP[j - 1, tau] + lambda * timestamps[tau])
            # thỏa mãn timestamps[t] - timestamps[tau] <= max_adjacent_gap.
            # Lưu (val, tau) với val = DP[j - 1, tau] + lambda * timestamps[tau].
            window: deque[tuple[float, int]] = deque()
            for t in range(j, T):
                tau = t - 1
                if dp[j - 1, tau] > -1e8:
                    val = float(dp[j - 1, tau] + lam * timestamps[tau])
                    while window and window[-1][0] <= val:
                        window.pop()
                    window.append((val, tau))

                t_now = timestamps[t]
                while window and (t_now - timestamps[window[0][1]] > max_adjacent_gap or t_now < timestamps[window[0][1]]):
                    window.popleft()

                if window:
                    best_val, best_prev = window[0]
                    dp[j, t] = sim[j, t] + (best_val - lam * t_now)
                    back[j, t] = best_prev
        else:
            # Running prefix-maximum thuần túy: O(1) per step t -> O(NT) toàn bảng
            # max_{tau < t} (DP[j - 1, tau] - lambda * (t - tau)) = max_{tau < t} (DP[j - 1, tau] + lambda * tau) - lambda * t
            max_val = -1e9
            best_prev = -1
            for t in range(j, T):
                tau = t - 1
                if dp[j - 1, tau] > -1e8:
                    val = float(dp[j - 1, tau] + lam * tau)
                    if val > max_val:
                        max_val = val
                        best_prev = tau

                if best_prev != -1:
                    dp[j, t] = sim[j, t] + (max_val - lam * t)
                    back[j, t] = best_prev

    # Tìm điểm kết thúc t_end thỏa mãn max_total_span
    best_total_score = -1e9
    best_path: list[int] = []

    terminals = np.argsort(-dp[N - 1])
    for t_end in terminals:
        score = float(dp[N - 1, t_end])
        if score <= -1e8:
            break
        # Reconstruct path
        path = [int(t_end)]
        curr = int(t_end)
        for j in range(N - 1, 0, -1):
            curr = int(back[j, curr])
            path.append(curr)
        path = path[::-1]

        if use_time_filter:
            span = timestamps[path[-1]] - timestamps[path[0]]
            if span <= max_total_span:
                return score, path
            elif best_total_score <= -1e8:
                best_total_score = score
                best_path = path
        else:
            return score, path

    return (best_total_score, best_path) if best_path else (-1e9, [])


# ---------------------------------------------------------------------------
# build_submission — NMS + Cartesian + monotone (spec §3)
# ---------------------------------------------------------------------------
def build_submission(
    video_id: str,
    cands:    list[list[int]],
    probs:    list[list[float]],
    max_sub:  int = 100,
    min_gap:  int = 15,
) -> list[dict[str, Any]]:
    """
    Sinh ≤100 câu nộp bài từ Cartesian product các ứng viên sau NMS.
    Format chuẩn BTC: <video_id>, <f_1>, ..., <f_N>
    min_gap >= 15 theo spec §6 bẫy 3.
    """
    def nms(fs: list[int], ps: list[float]) -> list[tuple[int, float]]:
        keep: list[tuple[int, float]] = []
        for f, p in sorted(zip(fs, ps), key=lambda x: -x[1]):
            if all(abs(f - g) >= min_gap for g, _ in keep):
                keep.append((f, p))
        return keep

    kept  = [nms(cands[j], probs[j]) for j in range(len(cands))]
    grids = [[f for f, _ in k] for k in kept]
    pmap  = [dict(k) for k in kept]

    combos: list[tuple] = []
    for c in product(*grids):
        if all(c[i] < c[i + 1] for i in range(len(c) - 1)):
            p_val = prod(pmap[i].get(c[i], 0.01) for i in range(len(c)))
            combos.append((c, p_val))

    combos.sort(key=lambda x: -x[1])

    submissions = []
    for c, conf in combos[:max_sub]:
        sub_str = f"{video_id}, {', '.join(str(f) for f in c)}"
        submissions.append({
            "video_id":         video_id,
            "frames":           list(c),
            "submission_code":  sub_str,
            "confidence_score": round(float(conf), 6),
        })
    return submissions


# ---------------------------------------------------------------------------
# TRAKEAlignmentService
# ---------------------------------------------------------------------------
class TRAKEAlignmentService:
    """
    Hệ thống TRAKE 3 Tầng chuẩn AIC 2026 & TRAKE_TEMPORAL_README.md.

    Tầng 1 : Group-by video_id → chọn top video ứng viên (spec §2.3).
             Fallback về vector_search+MongoDB nếu Qdrant không hỗ trợ groups.
    Tầng 2 : Viterbi DP Alignment → coarse frame path (spec §2.2).
    Tầng 3 : Temporal-Neighbor Refinement — rescore keyframe lân cận thực từ Qdrant,
              giữ ràng buộc đơn điệu prev_fine < fine_j (spec §2.4).
    Portfolio: NMS(min_gap≥15) + Cartesian + monotone filter (spec §3).
    """

    # Hằng số tuning — tối ưu độ trễ & mở rộng độ phủ ứng viên chuẩn SOTA
    _PER_EVENT_TOPK_VIDEOS = 40   # group-by limit per event (spec §2.3)
    _VIDEO_MATRIX_K        = 50   # fallback vector_search k
    _DP_TOP_VIDEOS         = 40   # tối đa 40 video đưa vào Viterbi DP để mở rộng độ phủ ứng viên
    _REFINE_WINDOW         = 12   # R — cửa sổ ±R keyframe cho Tầng 3 (spec §2.4)
    _REFINE_TOP_K          = 5    # top-K ứng viên mỗi event sau Tầng 3
    _NMS_MIN_GAP           = 15   # spec §6 bẫy 3: cách ≥15 frame giữa ứng viên cùng event
    _CONFIDENCE_THRESHOLD  = 1.5  # spec §3: phân bổ video-2 khi score_1/score_2 < ngưỡng
    _OVERALL_BOOST         = 1.2  # trọng số chuẩn hóa overall_description trong Stage 1 RRF
    _MAX_ADJACENT_GAP_SEC  = 240.0 # Ràng buộc tối đa 4 phút giữa 2 sự kiện kề nhau
    _MAX_TOTAL_SPAN_SEC    = 360.0 # Ràng buộc tối đa 6 phút cho toàn bộ chuỗi sự kiện

    def __init__(self, qdrant_store: QdrantVectorStore, mongo_repo: MongoMetadataRepository):
        self.qdrant_store = qdrant_store
        self.mongo_repo   = mongo_repo
        self.active_model = (os.getenv("ACTIVE_MODEL", "jina") or "jina").strip().lower()
        self.encoder      = get_encoder(self.active_model)

    # ── Tầng 1: Gom video ứng viên (Video-level Weighted RRF + Candidate Quota) ─
    def _stage1_candidate_videos(
        self,
        ev_matrix:          np.ndarray,
        overall_vec:        Optional[np.ndarray],
        target_vector_name: str,
        top_videos:         int,
        ocr_query:          Optional[str] = None,
        asr_query:          Optional[str] = None,
        exclude_video_ids:  Optional[list[str]] = None,
    ) -> tuple[list[str], dict[str, float], dict[str, float]]:
        """
        Gom video ứng viên bằng Video-level Weighted RRF kết hợp Hạn ngạch Đặc cách Quota (chuẩn SOTA).
        Tránh hiện tượng overall_vec đè bẹp các event con và bảo đảm OCR/ASR luôn được ưu tiên xứng đáng.
        """
        N = ev_matrix.shape[0]
        excluded_set = set(str(v).strip() for v in (exclude_video_ids or []) if str(v).strip())
        actual_top_k = max(self._DP_TOP_VIDEOS, top_videos, 40)
        per_event_k = max(self._PER_EVENT_TOPK_VIDEOS, actual_top_k)

        k_0   = 30.0   # Hằng số chuẩn hóa RRF
        w_e   = 1.0    # Trọng số mỗi event con
        w_ov  = 1.2    # Trọng số overall context
        w_ocr = 2.0    # Trọng số OCR text match
        w_asr = 1.8    # Trọng số ASR speech match

        rrf_scores: dict[str, float] = {}
        event_quota_vids: list[str] = []
        ocr_quota_vids: list[str] = []
        asr_quota_vids: list[str] = []

        # 1. Quét từng sự kiện con (E_1 ... E_N) qua query_points_groups
        for ev_idx in range(N):
            ev_vec = ev_matrix[ev_idx].tolist()
            vids_in_ev: list[str] = []

            if self.qdrant_store.client is not None:
                try:
                    groups_result = self.qdrant_store.client.query_points_groups(
                        collection_name="aic2026_keyframes",
                        query=ev_vec,
                        using=target_vector_name,
                        group_by="video_id",
                        group_size=1,
                        limit=per_event_k,
                    )
                    vids_in_ev = [
                        str(grp.id) for grp in groups_result.groups
                        if str(grp.id) not in excluded_set
                    ]
                except Exception as e:
                    logger.debug("query_points_groups unavailable (%s), fallback to vector_search", e)

            # Fallback: vector_search + Qdrant/MongoDB payload retrieval
            if not vids_in_ev:
                res = self.qdrant_store.vector_search(
                    query_vector=ev_vec, k=self._VIDEO_MATRIX_K, model_name=target_vector_name
                )
                idx_list = [idx for idx, _ in res]
                docs = self.qdrant_store.get_payload_by_indices(idx_list)
                if not docs:
                    docs = self.mongo_repo.get_by_indices(idx_list)
                seen_ev = set()
                for d in docs:
                    v_id = str(d.get("video_id") or d.get("L") or "")
                    if v_id and v_id not in excluded_set and v_id not in seen_ev:
                        seen_ev.add(v_id)
                        vids_in_ev.append(v_id)

            for r, v_id in enumerate(vids_in_ev):
                rrf_scores[v_id] = rrf_scores.get(v_id, 0.0) + (w_e / (k_0 + r))
                if r < 2 and v_id not in event_quota_vids:
                    event_quota_vids.append(v_id)

        # 2. Ngữ cảnh toàn cục (Overall Context Anchor)
        if overall_vec is not None:
            vids_ov: list[str] = []
            if self.qdrant_store.client is not None:
                try:
                    groups_result = self.qdrant_store.client.query_points_groups(
                        collection_name="aic2026_keyframes",
                        query=overall_vec.tolist(),
                        using=target_vector_name,
                        group_by="video_id",
                        group_size=1,
                        limit=per_event_k * 2,
                    )
                    vids_ov = [
                        str(grp.id) for grp in groups_result.groups
                        if str(grp.id) not in excluded_set
                    ]
                except Exception as e:
                    logger.debug("query_points_groups for overall_vec unavailable (%s)", e)

            if not vids_ov:
                res_ov = self.qdrant_store.vector_search(
                    query_vector=overall_vec.tolist(), k=self._VIDEO_MATRIX_K * 2, model_name=target_vector_name
                )
                idx_list_ov = [idx for idx, _ in res_ov]
                docs_ov = self.qdrant_store.get_payload_by_indices(idx_list_ov)
                if not docs_ov:
                    docs_ov = self.mongo_repo.get_by_indices(idx_list_ov)
                seen_ov = set()
                for d in docs_ov:
                    v_id = str(d.get("video_id") or d.get("L") or "")
                    if v_id and v_id not in excluded_set and v_id not in seen_ov:
                        seen_ov.add(v_id)
                        vids_ov.append(v_id)

            for r, v_id in enumerate(vids_ov):
                rrf_scores[v_id] = rrf_scores.get(v_id, 0.0) + (w_ov / (k_0 + r))

        # 3. Boost theo OCR text (nếu người dùng có nhập)
        ocr_video_bonus: dict[str, float] = {}
        if ocr_query and ocr_query.strip():
            clean_ocr = ocr_query.strip()
            ocr_docs = self.mongo_repo.search_ocr(query=clean_ocr, limit=100)
            vid_ocr_stats: dict[str, dict[str, Any]] = {}
            for d in ocr_docs:
                v_id = str(d.get("video_id") or d.get("L") or "")
                if not v_id or v_id in excluded_set:
                    continue
                sc = float(d.get("score", 1.0))
                txt = f"{d.get('ocr_text', '')} {d.get('text', '')}".lower()
                is_exact = any(tok in txt for tok in clean_ocr.lower().split() if len(tok) >= 2)
                if v_id not in vid_ocr_stats:
                    vid_ocr_stats[v_id] = {"count": 0, "max_score": 0.0, "exact_hits": 0}
                vid_ocr_stats[v_id]["count"] += 1
                vid_ocr_stats[v_id]["max_score"] = max(vid_ocr_stats[v_id]["max_score"], sc)
                if is_exact:
                    vid_ocr_stats[v_id]["exact_hits"] += 1

            sorted_ocr_vids = sorted(
                vid_ocr_stats.keys(),
                key=lambda v: (
                    vid_ocr_stats[v]["exact_hits"] > 0,
                    vid_ocr_stats[v]["count"],
                    vid_ocr_stats[v]["max_score"]
                ),
                reverse=True
            )
            for r, v_id in enumerate(sorted_ocr_vids):
                rrf_scores[v_id] = rrf_scores.get(v_id, 0.0) + (w_ocr / (k_0 + r))
                ocr_video_bonus[v_id] = round(1.0 / (1.0 + r * 0.1), 4)
                if r < 10 and v_id not in ocr_quota_vids:
                    ocr_quota_vids.append(v_id)

        # 4. Boost theo ASR text (nếu người dùng có nhập)
        asr_video_bonus: dict[str, float] = {}
        if asr_query and asr_query.strip():
            clean_asr = asr_query.strip()
            asr_docs = self.mongo_repo.search_asr(query=clean_asr, limit=100)
            vid_asr_stats: dict[str, dict[str, Any]] = {}
            for d in asr_docs:
                v_id = str(d.get("video_id") or d.get("L") or "")
                if not v_id or v_id in excluded_set:
                    continue
                sc = float(d.get("score", 1.0))
                txt = str(d.get("text", "")).lower()
                is_exact = any(tok in txt for tok in clean_asr.lower().split() if len(tok) >= 2)
                if v_id not in vid_asr_stats:
                    vid_asr_stats[v_id] = {"count": 0, "max_score": 0.0, "exact_hits": 0}
                vid_asr_stats[v_id]["count"] += 1
                vid_asr_stats[v_id]["max_score"] = max(vid_asr_stats[v_id]["max_score"], sc)
                if is_exact:
                    vid_asr_stats[v_id]["exact_hits"] += 1

            sorted_asr_vids = sorted(
                vid_asr_stats.keys(),
                key=lambda v: (
                    vid_asr_stats[v]["exact_hits"] > 0,
                    vid_asr_stats[v]["count"],
                    vid_asr_stats[v]["max_score"]
                ),
                reverse=True
            )
            for r, v_id in enumerate(sorted_asr_vids):
                rrf_scores[v_id] = rrf_scores.get(v_id, 0.0) + (w_asr / (k_0 + r))
                asr_video_bonus[v_id] = round(1.0 / (1.0 + r * 0.1), 4)
                if r < 10 and v_id not in asr_quota_vids:
                    asr_quota_vids.append(v_id)

        # 5. Hợp nhất: Ưu tiên Quota đặc cách (OCR/ASR + Event tops) và xếp hạng RRF
        priority_vids = ocr_quota_vids + asr_quota_vids + event_quota_vids
        sorted_by_rrf = [v for v, _ in sorted(rrf_scores.items(), key=lambda x: -x[1]) if v not in excluded_set]
        final_candidates = list(dict.fromkeys(priority_vids + sorted_by_rrf))
        return final_candidates[:actual_top_k], ocr_video_bonus, asr_video_bonus

    # ── Tầng 2: Viterbi DP trên từng video ứng viên ───────────────────────────
    def _stage2_viterbi(
        self,
        candidate_video_ids: list[str],
        ev_matrix:           np.ndarray,
        target_vector_name:  str,
        max_adjacent_gap:    float = 240.0,
        max_total_span:      float = 360.0,
        ocr_video_bonus:     Optional[dict[str, float]] = None,
        asr_video_bonus:     Optional[dict[str, float]] = None,
    ) -> tuple[list[dict], dict]:
        """
        Chạy Viterbi DP Alignment trên từng video ứng viên có ràng buộc thời gian.
        Trả về (ranked_videos sorted by dp_score + proportional ocr/asr bonus, video_matrices_cache).
        """
        ranked_videos:        list[dict] = []
        video_matrices_cache: dict       = {}
        N = ev_matrix.shape[0]

        from concurrent.futures import ThreadPoolExecutor

        def _fetch_vm(v: str):
            return v, self.qdrant_store.video_matrix(v, using=target_vector_name)

        max_workers = min(8, max(2, len(candidate_video_ids)))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            fetched_matrices = list(executor.map(_fetch_vm, candidate_video_ids))

        for vid, (frame_ids, orders, payloads, V) in fetched_matrices:
            if len(frame_ids) < N or V.shape[0] < N:
                continue

            stamps = [float(p.get("frame_stamp", 0.0)) for p in payloads]
            sim = ev_matrix @ V.T  # [N, T] cosine similarity
            dp_score, dp_path = dp_align(
                sim,
                timestamps=stamps,
                max_adjacent_gap=max_adjacent_gap,
                max_total_span=max_total_span,
            )

            if dp_score > -1e8 and len(dp_path) == N:
                span_sec = max(0.0, stamps[dp_path[-1]] - stamps[dp_path[0]]) if len(stamps) > dp_path[-1] else 0.0
                ocr_b_val = float((ocr_video_bonus or {}).get(vid, 0.0))
                asr_b_val = float((asr_video_bonus or {}).get(vid, 0.0))
                has_ocr = ocr_b_val > 0.0
                has_asr = asr_b_val > 0.0

                # Hệ số nhân thưởng tỷ lệ theo dp_score và độ chuẩn xác của OCR/ASR
                mult = 1.0
                if has_ocr:
                    mult += 0.15 * ocr_b_val  # Thưởng tới 15% theo chất lượng OCR
                if has_asr:
                    mult += 0.15 * asr_b_val  # Thưởng tới 15% theo chất lượng ASR

                ocr_add = 0.10 * ocr_b_val if has_ocr else 0.0
                asr_add = 0.10 * asr_b_val if has_asr else 0.0

                if dp_score > 0.3:
                    final_score = (dp_score * mult) + ocr_add + asr_add
                else:
                    # Video có dp_score thị giác quá thấp: không được boost vượt mặt các video đúng chuỗi
                    final_score = dp_score + (ocr_add + asr_add) * 0.5

                calculated_ocr_bonus = (ocr_add + (dp_score * 0.15 * ocr_b_val if has_ocr else 0.0)) if dp_score > 0.3 else (ocr_add * 0.5)
                calculated_asr_bonus = (asr_add + (dp_score * 0.15 * asr_b_val if has_asr else 0.0)) if dp_score > 0.3 else (asr_add * 0.5)

                ranked_videos.append({
                    "video_id":     vid,
                    "score":        round(float(final_score), 4),
                    "dp_score":     round(float(dp_score), 4),
                    "ocr_bonus":    round(float(calculated_ocr_bonus), 4),
                    "asr_bonus":    round(float(calculated_asr_bonus), 4),
                    "has_ocr_match": has_ocr,
                    "has_asr_match": has_asr,
                    "coverage":     1.0,
                    "span_seconds": round(float(span_sec), 2),
                    "frame_ids":    [frame_ids[t] for t in dp_path],
                    "payloads":     [payloads[t] for t in dp_path],
                    "dp_path":      dp_path,
                    "sim_matrix":   sim,
                })
                video_matrices_cache[vid] = (frame_ids, orders, payloads, V)

        ranked_videos.sort(key=lambda x: -x["score"])
        return ranked_videos, video_matrices_cache

    # ── Tầng 3: Temporal-Neighbor Refinement (spec §2.4) ──────────────────────
    def _stage3_refine(
        self,
        coarse_frame_ids: list[int],
        ev_matrix:        np.ndarray,
        frame_ids_all:    list[int],
        V_all:            np.ndarray,
    ) -> tuple[list[list[int]], list[list[float]]]:
        """
        Tầng 3 (spec §2.4): Với mỗi event j, lấy keyframe lân cận ±_REFINE_WINDOW
        xung quanh coarse frame (đã có trong Qdrant), rescore bằng cosine similarity
        thực sự với ev_matrix[j]. Giữ ràng buộc đơn điệu: prev_fine_t < window_lo.

        Trả về:
            all_cands[j]: top-K frame_id ứng viên của event j
            all_probs[j]: cosine score tương ứng
        """
        N         = ev_matrix.shape[0]
        T         = len(frame_ids_all)
        fid_to_t  = {fid: t for t, fid in enumerate(frame_ids_all)}

        all_cands:  list[list[int]]   = []
        all_probs:  list[list[float]] = []
        prev_fine_t = -1  # chỉ số t của frame tốt nhất event trước (giữ đơn điệu)

        for j in range(N):
            coarse_fid = coarse_frame_ids[j]
            coarse_t   = fid_to_t.get(coarse_fid, 0)

            # Cửa sổ lân cận, đảm bảo lo > prev_fine_t (spec §2.4 prev_fine logic)
            lo = max(prev_fine_t + 1, coarse_t - self._REFINE_WINDOW)
            hi = min(T - 1,           coarse_t + self._REFINE_WINDOW)

            if lo > hi:
                # Hết không gian đơn điệu → fallback về coarse frame
                score_coarse = float(ev_matrix[j] @ V_all[coarse_t])
                all_cands.append([coarse_fid])
                all_probs.append([score_coarse])
                prev_fine_t = coarse_t
                continue

            # Rescore tất cả keyframe trong cửa sổ bằng cosine similarity thực sự
            window_t  = list(range(lo, hi + 1))
            window_V  = V_all[window_t]                        # [W, D]
            scores    = (ev_matrix[j] @ window_V.T).tolist()   # [W]

            # Sắp xếp và lấy top-K
            indexed   = sorted(zip(scores, window_t), key=lambda x: -x[0])
            top_k     = indexed[:self._REFINE_TOP_K]

            cand_fids   = [frame_ids_all[t] for _, t in top_k]
            cand_scores = [float(s) for s, _ in top_k]

            # Cập nhật prev_fine_t = best keyframe index (giữ đơn điệu cho event tiếp theo)
            prev_fine_t = top_k[0][1]

            all_cands.append(cand_fids)
            all_probs.append(cand_scores)

        return all_cands, all_probs

    # ── Luồng TRAKE hoàn chỉnh (spec §4) ─────────────────────────────────────
    def process_trake(
        self,
        event_descriptions:  list[str],
        overall_description: Optional[str] = None,
        ocr_query:          Optional[str] = None,
        asr_query:          Optional[str] = None,
        top_k_videos:        int = 25,
        max_submissions:     int = 100,
        exclude_video_ids:   Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """
        Quy trình TRAKE 3 Tầng hoàn chỉnh — chuẩn spec TRAKE_TEMPORAL_README.
        Hỗ trợ ràng buộc thời gian (3-5 phút), đề xuất lên tới 25 video đầu (giảm độ trễ), và loại trừ exclude_video_ids.
        """
        if not event_descriptions:
            return {"ok": False, "error": "Danh sách sự kiện không được để trống"}

        N              = len(event_descriptions)
        raw_events_vi = [ev.strip() for ev in event_descriptions]

        # Với Jina: Jina Omni là mô hình đa ngôn ngữ gốc (multilingual) hiểu trực tiếp Tiếng Việt
        # → encode trực tiếp Tiếng Việt trong 0.05s, không phụ thuộc API dịch ngoài và triệt tiêu độ trễ mạng/lỗi quota.
        if self.active_model == "jina":
            ev_matrix: np.ndarray = self.encoder.encode_text(raw_events_vi)
        else:
            event_texts_en = translate_events_batch(raw_events_vi)
            ev_matrix: np.ndarray = self.encoder.encode_text(event_texts_en)

        # Tổng hợp ngữ cảnh toàn cục (Global Context Anchor — tương tự KIS) để gom video ứng viên chuẩn xác nhất
        full_context_parts = []
        if overall_description and overall_description.strip():
            full_context_parts.append(overall_description.strip())
        full_context_parts.extend(raw_events_vi)
        full_context_str = ". ".join(full_context_parts)

        overall_vec: Optional[np.ndarray] = None
        if full_context_str:
            if self.active_model == "jina":
                # Jina là mô hình đa ngôn ngữ gốc (multilingual) → encode trực tiếp siêu tốc 0.02s
                overall_vec = self.encoder.encode_text([full_context_str])[0]
            else:
                overall_en  = translate_vi_to_en(full_context_str)
                overall_enc = self.encoder.encode_text([overall_en])
                overall_vec = overall_enc[0]
            logger.info("TRAKE Global Anchor tạo thành công: %r", full_context_str[:80])

        avail = self.qdrant_store.get_available_vectors()
        if self.active_model in avail:
            target_vector_name = self.active_model
        elif ev_matrix.shape[1] == 1280 and "clip" in avail:
            target_vector_name = "clip"
        elif ev_matrix.shape[1] == 1024 and "jina" in avail:
            target_vector_name = "jina"
        elif ev_matrix.shape[1] == 1024 and "beit3" in avail:
            target_vector_name = "beit3"
        elif avail:
            target_vector_name = list(avail)[0]
        else:
            target_vector_name = self.active_model

        # ══ TẦNG 1: Gom video ứng viên ═══════════════════════════════════════
        candidate_video_ids, ocr_video_bonus, asr_video_bonus = self._stage1_candidate_videos(
            ev_matrix=ev_matrix,
            overall_vec=overall_vec,
            target_vector_name=target_vector_name,
            top_videos=top_k_videos if top_k_videos else self._DP_TOP_VIDEOS,
            ocr_query=ocr_query,
            asr_query=asr_query,
            exclude_video_ids=exclude_video_ids,
        )
        if not candidate_video_ids:
            return {"ok": False, "error": "Không tìm thấy video ứng viên phù hợp trong cơ sở dữ liệu"}

        logger.info("Stage 1: %d candidates: %s (OCR matches: %d, ASR matches: %d)", len(candidate_video_ids), candidate_video_ids[:5], len(ocr_video_bonus), len(asr_video_bonus))

        # ══ TẦNG 2: Viterbi DP với Ràng Buộc Thời Gian ════════════════════════
        ranked_videos, video_matrices_cache = self._stage2_viterbi(
            candidate_video_ids=candidate_video_ids,
            ev_matrix=ev_matrix,
            target_vector_name=target_vector_name,
            max_adjacent_gap=self._MAX_ADJACENT_GAP_SEC,
            max_total_span=self._MAX_TOTAL_SPAN_SEC,
            ocr_video_bonus=ocr_video_bonus,
            asr_video_bonus=asr_video_bonus,
        )
        if not ranked_videos:
            return {"ok": False, "error": "Không tìm thấy chuỗi khung hình thỏa mãn tính đơn điệu thời gian"}

        logger.info("Stage 2: top=%s score=%.4f (dp=%.4f, ocr=%.2f) span=%.1fs", ranked_videos[0]["video_id"], ranked_videos[0]["score"], ranked_videos[0]["dp_score"], ranked_videos[0].get("ocr_bonus", 0.0), ranked_videos[0].get("span_seconds", 0.0))

        # ══ TẦNG 3 + PORTFOLIO CHO CÁC VIDEO HÀNG ĐẦU ════════════════════════
        use_two_videos = (
            len(ranked_videos) > 1
            and ranked_videos[1]["score"] > 0
            and ranked_videos[0]["score"] / ranked_videos[1]["score"] < self._CONFIDENCE_THRESHOLD
        )
        videos_to_process = ranked_videos[:2] if use_two_videos else ranked_videos[:1]

        all_submissions: list[dict] = []
        primary_submissions: list[dict] = []

        for v_rank, v_cand in enumerate(videos_to_process):
            vid = v_cand["video_id"]
            if vid not in video_matrices_cache:
                continue

            frame_ids_all, _, payloads_all, V_all = video_matrices_cache[vid]

            # Tầng 3: Tinh chỉnh temporal neighbor
            event_cands, event_probs = self._stage3_refine(
                coarse_frame_ids=v_cand["frame_ids"],
                ev_matrix=ev_matrix,
                frame_ids_all=frame_ids_all,
                V_all=V_all,
            )

            # Phân bổ slot portfolio
            if v_rank == 0:
                slot = max_submissions if not use_two_videos else (max_submissions * 2 // 3)
            else:
                slot = max_submissions - len(all_submissions)

            subs = build_submission(
                video_id=vid,
                cands=event_cands,
                probs=event_probs,
                max_sub=slot,
                min_gap=self._NMS_MIN_GAP,
            )
            if v_rank == 0:
                primary_submissions = subs
            all_submissions.extend(subs)

        all_submissions = all_submissions[:max_submissions]

        # ══ Xây dựng danh sách đầy đủ 50 video ứng viên cho UI ════════════════
        all_candidate_videos_output: list[dict[str, Any]] = []
        for r_idx, v_cand in enumerate(ranked_videos[:top_k_videos]):
            vid = v_cand["video_id"]
            frame_ids_all, _, payloads_all, _ = video_matrices_cache.get(vid, ([], [], [], None))
            fid_to_payload = {fid: payloads_all[t] for t, fid in enumerate(frame_ids_all)} if payloads_all else {}

            c_events = []
            for j in range(N):
                c_fid = v_cand["frame_ids"][j]
                c_score = float(v_cand["sim_matrix"][j, v_cand["dp_path"][j]]) if (v_cand.get("sim_matrix") is not None and len(v_cand.get("dp_path", [])) > j) else 0.5
                cp = fid_to_payload.get(c_fid, v_cand["payloads"][j] if j < len(v_cand.get("payloads", [])) else {})
                t_sec = cp.get("frame_stamp", 0.0)
                c_events.append({
                    "point_id":          f"trake_{vid}_ev_{j + 1}",
                    "event_index":       j + 1,
                    "event_description": event_descriptions[j],
                    "frame_id":          c_fid,
                    "frame_stamp":       round(float(t_sec), 2),
                    "timestamp_ms":      int(t_sec * 1000),
                    "score":             round(float(c_score), 4),
                    "similarity_score":  round(float(c_score), 4),
                    "video_id":          vid,
                    "path":              cp.get("path", ""),
                    "video_url":         cp.get("video_url", ""),
                    "ocr_text":          cp.get("ocr_text", ""),
                    "fps":               cp.get("fps", 25.0),
                })

            c_sub_code = f"{vid}, {', '.join(str(ev['frame_id']) for ev in c_events)}"
            all_candidate_videos_output.append({
                "rank":            r_idx + 1,
                "video_id":        vid,
                "score":           v_cand["score"],
                "dp_score":        v_cand["dp_score"],
                "ocr_bonus":       v_cand.get("ocr_bonus", 0.0),
                "asr_bonus":       v_cand.get("asr_bonus", 0.0),
                "has_ocr_match":   v_cand.get("has_ocr_match", False),
                "has_asr_match":   v_cand.get("has_asr_match", False),
                "span_seconds":    v_cand.get("span_seconds", 0.0),
                "submission_code": c_sub_code,
                "aligned_events":  c_events,
            })

        # ══ Định dạng chi tiết cho Top 1 Video ════════════════════════════════
        top1 = ranked_videos[0]
        selected_vid = top1["video_id"]

        if selected_vid in video_matrices_cache:
            frame_ids_all, _, payloads_all, V_all = video_matrices_cache[selected_vid]
            fid_to_payload = {fid: payloads_all[t] for t, fid in enumerate(frame_ids_all)}
            event_cands_ui, event_probs_ui = self._stage3_refine(
                coarse_frame_ids=top1["frame_ids"],
                ev_matrix=ev_matrix,
                frame_ids_all=frame_ids_all,
                V_all=V_all,
            )
        else:
            fid_to_payload = {}
            event_cands_ui = [[fid] for fid in top1["frame_ids"]]
            event_probs_ui = [[0.5]] * N

        aligned_events_ui: list[dict] = []
        for j in range(N):
            best_fid   = event_cands_ui[j][0] if event_cands_ui[j] else top1["frame_ids"][j]
            best_score = event_probs_ui[j][0]  if event_probs_ui[j] else 0.5
            p = fid_to_payload.get(best_fid, {})
            t_sec = p.get("frame_stamp", 0.0)
            aligned_events_ui.append({
                "point_id":          f"trake_ev_{j + 1}",
                "event_index":       j + 1,
                "event_description": event_descriptions[j],
                "frame_id":          best_fid,
                "frame_stamp":       round(float(t_sec), 2),
                "timestamp_ms":      int(t_sec * 1000),
                "score":             round(float(best_score), 4),
                "similarity_score":  round(float(best_score), 4),
                "video_id":          selected_vid,
                "path":              p.get("path", ""),
                "video_url":         p.get("video_url", ""),
                "ocr_text":          p.get("ocr_text", ""),
                "fps":               p.get("fps", 25.0),
            })

        # Cập nhật lại aligned_events của Top 1 trong candidate list với kết quả Refine
        if all_candidate_videos_output:
            all_candidate_videos_output[0]["aligned_events"] = aligned_events_ui

        # Trích xuất toàn bộ dải khung hình cho Top 1
        f_first = aligned_events_ui[0]["frame_id"] if aligned_events_ui else 0
        f_last = aligned_events_ui[-1]["frame_id"] if aligned_events_ui else 0
        span_keyframes = self.get_event_span_keyframes(selected_vid, f_first, f_last, margin=15)

        official_code = (
            all_submissions[0]["submission_code"]
            if all_submissions
            else f"{selected_vid}, {', '.join(str(ev['frame_id']) for ev in aligned_events_ui)}"
        )

        portfolio_strategy = f"Allocated {len(primary_submissions)} slots for {selected_vid}"
        if use_two_videos and len(ranked_videos) > 1:
            portfolio_strategy += f" and {len(all_submissions) - len(primary_submissions)} slots for {ranked_videos[1]['video_id']}"

        return {
            "ok": True,
            "selected_video_id": selected_vid,
            "primary_submission_code": official_code,
            "candidate_videos": all_candidate_videos_output,
            "total_candidates": len(all_candidate_videos_output),
            "stage1_retrieval": {
                "selected_video_id": selected_vid,
                "candidate_videos": [
                    {
                        "rank": c["rank"],
                        "video_id": c["video_id"],
                        "score": c["score"],
                        "span_seconds": c["span_seconds"],
                        "submission_code": c["submission_code"]
                    }
                    for c in all_candidate_videos_output
                ],
            },
            "stage2_alignment": {
                "aligned_events": aligned_events_ui,
                "span_keyframes": span_keyframes,
            },
            "span_keyframes": span_keyframes,
            "submission": {
                "video_id":           selected_vid,
                "submission_code":    official_code,
                "portfolio_strategy": portfolio_strategy,
                "all_submissions":    all_submissions[:max_submissions],
            },
        }

    def get_event_span_keyframes(
        self,
        video_id: str,
        f_first: int,
        f_last: int,
        margin: int = 15,
    ) -> list[dict[str, Any]]:
        """
        Trích xuất toàn bộ chuỗi khung hình từ [E_1 - 15 frames] đến [E_N + 15 frames],
        bao gồm 100% tất cả keyframes ở khoảng giữa [E_1, E_N] trong cùng video.
        """
        try:
            frame_ids_all, orders, payloads_all, _ = self.qdrant_store.video_matrix(video_id)
            if not frame_ids_all:
                return []

            fid_to_pos = {fid: i for i, fid in enumerate(frame_ids_all)}
            pos_first = fid_to_pos.get(f_first, 0)
            pos_last = fid_to_pos.get(f_last, len(frame_ids_all) - 1)
            if pos_first > pos_last:
                pos_first, pos_last = pos_last, pos_first

            start_pos = max(0, pos_first - margin)
            end_pos = min(len(frame_ids_all) - 1, pos_last + margin)

            span_frames = []
            for p in range(start_pos, end_pos + 1):
                fid = frame_ids_all[p]
                pld = payloads_all[p] if p < len(payloads_all) else {}
                stamp = pld.get("frame_stamp", 0.0)
                span_frames.append({
                    "video_id": video_id,
                    "frame_id": fid,
                    "keyframe_order": orders[p] if p < len(orders) else p,
                    "frame_stamp": round(float(stamp), 2),
                    "timestamp_ms": int(stamp * 1000),
                    "path": pld.get("path", ""),
                    "video_url": pld.get("video_url", ""),
                    "ocr_text": pld.get("ocr_text", ""),
                    "fps": pld.get("fps", 25.0),
                    "is_event_anchor": (fid in [f_first, f_last]),
                })
            return span_frames
        except Exception as e:
            logger.warning("get_event_span_keyframes error: %s", e)
            return []

    def temporal_neighbors(self, video_id: str, keyframe_order: int, window: int = 10) -> list[dict]:
        """Xem lân cận ±N keyframe quanh 1 frame theo keyframe_order."""
        return self.qdrant_store.temporal_neighbors(video_id=video_id, keyframe_order=keyframe_order, window=window)

    def temporal_rerank(self, q1: str, q2: str, k: int = 200, wd_frames: int = 300) -> list[int]:
        """Rerank chuỗi 2 mệnh đề A rồi sau đó B theo thứ tự thời gian frame_id trong cùng video."""
        if self.active_model == "jina":
            q1_vec = self.encoder.encode_text([q1])[0].tolist()
            q2_vec = self.encoder.encode_text([q2])[0].tolist()
        else:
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
