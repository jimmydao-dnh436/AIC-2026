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
    augment_query,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# dp_align — Viterbi Prefix-Max (spec §2.2 — giữ nguyên, đã đúng hoàn toàn)
# ---------------------------------------------------------------------------
def dp_align(sim: np.ndarray) -> tuple[float, list[int]]:
    """
    Thuật toán Viterbi Dynamic Programming với Prefix-Max.
    Tìm chuỗi khoảnh khắc đơn điệu nghiêm ngặt t_1 < t_2 < ... < t_N
    cực đại hóa tổng Cosine Similarity.
    sim: shape [N, T] (N sự kiện, T keyframes theo thời gian).
    """
    N, T = sim.shape
    if T < N or T == 0 or N == 0:
        return -1e9, []

    dp   = np.full((N, T), -1e9, dtype=np.float32)
    back = np.zeros((N, T), dtype=np.int32)
    dp[0] = sim[0]

    for j in range(1, N):
        best_val, best_t = -1e9, 0
        for t in range(T):
            if t > 0 and dp[j - 1][t - 1] > best_val:
                best_val, best_t = dp[j - 1][t - 1], t - 1
            dp[j][t] = sim[j][t] + best_val
            back[j][t] = best_t

    t     = int(np.argmax(dp[N - 1]))
    score = float(dp[N - 1][t])
    if score <= -1e8:
        return -1e9, []

    path = [t]
    for j in range(N - 1, 0, -1):
        t = int(back[j][t])
        path.append(t)

    return score, path[::-1]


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

    # Hằng số tuning — bám spec §6
    _PER_EVENT_TOPK_VIDEOS = 15   # group-by limit per event (spec §2.3)
    _VIDEO_MATRIX_K        = 50   # fallback vector_search k
    _DP_TOP_VIDEOS         = 10   # tối đa video đưa vào Viterbi DP
    _REFINE_WINDOW         = 12   # R — cửa sổ ±R keyframe cho Tầng 3 (spec §2.4)
    _REFINE_TOP_K          = 5    # top-K ứng viên mỗi event sau Tầng 3
    _NMS_MIN_GAP           = 15   # spec §6 bẫy 3: cách ≥15 frame giữa ứng viên cùng event
    _CONFIDENCE_THRESHOLD  = 1.5  # spec §3: phân bổ video-2 khi score_1/score_2 < ngưỡng
    _OVERALL_BOOST         = 1.5  # trọng số boost overall_description trong Stage 1

    def __init__(self, qdrant_store: QdrantVectorStore, mongo_repo: MongoMetadataRepository):
        self.qdrant_store = qdrant_store
        self.mongo_repo   = mongo_repo
        self.active_model = (os.getenv("ACTIVE_MODEL", "jina") or "jina").strip().lower()
        self.encoder      = get_encoder(self.active_model)

    # ── Tầng 1: Gom video ứng viên ────────────────────────────────────────────
    def _stage1_candidate_videos(
        self,
        ev_matrix:          np.ndarray,
        overall_vec:        Optional[np.ndarray],
        target_vector_name: str,
        top_videos:         int,
        ocr_query:          Optional[str] = None,
        asr_query:          Optional[str] = None,
    ) -> list[str]:
        """
        Gom video ứng viên bằng query_points_groups kết hợp OCR và ASR boost (nhanh, chuẩn spec §2.3).
        Fallback về vector_search + MongoDB nếu Qdrant version không hỗ trợ groups.
        """
        candidate_scores: dict[str, float] = {}
        N = ev_matrix.shape[0]

        for ev_idx in range(N):
            ev_vec   = ev_matrix[ev_idx].tolist()
            group_ok = False

            # Thử dùng query_points_groups — đúng spec, nhanh nhất
            if self.qdrant_store.client is not None:
                try:
                    groups_result = self.qdrant_store.client.query_points_groups(
                        collection_name="aic2026_keyframes",
                        query=ev_vec,
                        using=target_vector_name,
                        group_by="video_id",
                        group_size=1,
                        limit=self._PER_EVENT_TOPK_VIDEOS,
                    )
                    for grp in groups_result.groups:
                        v_id = str(grp.id)
                        candidate_scores[v_id] = candidate_scores.get(v_id, 0.0) + 1.0
                    group_ok = True
                except Exception as e:
                    logger.debug("query_points_groups unavailable (%s), fallback to vector_search", e)

            # Fallback: vector_search + MongoDB round-trip
            if not group_ok:
                res      = self.qdrant_store.vector_search(
                    query_vector=ev_vec, k=self._VIDEO_MATRIX_K, model_name=target_vector_name
                )
                idx_list = [idx for idx, _ in res]
                docs     = self.mongo_repo.get_by_indices(idx_list)
                for d in docs:
                    v_id = d.get("video_id") or d.get("L")
                    if v_id:
                        candidate_scores[v_id] = candidate_scores.get(v_id, 0.0) + 1.0

        # Boost theo overall_description
        if overall_vec is not None:
            res_ov  = self.qdrant_store.vector_search(
                query_vector=overall_vec.tolist(), k=self._VIDEO_MATRIX_K, model_name=target_vector_name
            )
            docs_ov = self.mongo_repo.get_by_indices([idx for idx, _ in res_ov])
            boost   = max(self._OVERALL_BOOST, N * 0.5)
            for d in docs_ov:
                v_id = d.get("video_id") or d.get("L")
                if v_id:
                    candidate_scores[v_id] = candidate_scores.get(v_id, 0.0) + boost

        # Boost theo OCR text (nếu người dùng có nhập)
        if ocr_query and ocr_query.strip():
            ocr_matches = self.mongo_repo.fuzzy_search(text=ocr_query.strip(), k=50)
            ocr_docs = self.mongo_repo.get_by_indices(ocr_matches)
            for d in ocr_docs:
                v_id = d.get("video_id") or d.get("L")
                if v_id:
                    candidate_scores[v_id] = candidate_scores.get(v_id, 0.0) + 2.0

        # Boost theo ASR text (nếu người dùng có nhập)
        if asr_query and asr_query.strip():
            asr_matches = self.mongo_repo.fuzzy_search(asr_text=asr_query.strip(), k=50)
            asr_docs = self.mongo_repo.get_by_indices(asr_matches)
            for d in asr_docs:
                v_id = d.get("video_id") or d.get("L")
                if v_id:
                    candidate_scores[v_id] = candidate_scores.get(v_id, 0.0) + 2.0

        ranked = sorted(candidate_scores.items(), key=lambda x: -x[1])
        return [v for v, _ in ranked[:top_videos]]

    # ── Tầng 2: Viterbi DP trên từng video ứng viên ───────────────────────────
    def _stage2_viterbi(
        self,
        candidate_video_ids: list[str],
        ev_matrix:           np.ndarray,
        target_vector_name:  str,
    ) -> tuple[list[dict], dict]:
        """
        Chạy Viterbi DP Alignment trên từng video ứng viên.
        Trả về (ranked_videos sorted by dp_score, video_matrices_cache).
        """
        ranked_videos:        list[dict] = []
        video_matrices_cache: dict       = {}
        N = ev_matrix.shape[0]

        for vid in candidate_video_ids:
            frame_ids, orders, payloads, V = self.qdrant_store.video_matrix(vid, using=target_vector_name)
            if len(frame_ids) < N or V.shape[0] < N:
                continue

            sim               = ev_matrix @ V.T  # [N, T] cosine similarity
            dp_score, dp_path = dp_align(sim)

            if dp_score > -1e8 and len(dp_path) == N:
                ranked_videos.append({
                    "video_id":   vid,
                    "score":      round(float(dp_score), 4),
                    "coverage":   1.0,
                    "frame_ids":  [frame_ids[t] for t in dp_path],
                    "payloads":   [payloads[t] for t in dp_path],
                    "dp_path":    dp_path,
                    "sim_matrix": sim,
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
        top_k_videos:        int = 8,
        max_submissions:     int = 100,
    ) -> dict[str, Any]:
        """
        Quy trình TRAKE 3 Tầng hoàn chỉnh — chuẩn spec TRAKE_TEMPORAL_README.

        Args:
            event_descriptions:  Danh sách mô tả sự kiện (E1..EN).
            overall_description: Mô tả tổng quát video (tùy chọn).
            ocr_query:          Từ khóa OCR bổ trợ (tùy chọn).
            asr_query:          Từ khóa ASR bổ trợ (tùy chọn).
            top_k_videos:        Số video ứng viên tối đa đưa vào Viterbi.
            max_submissions:     Số lượng câu nộp portfolio tối đa (≤100).
        """
        if not event_descriptions:
            return {"ok": False, "error": "Danh sách sự kiện không được để trống"}

        N              = len(event_descriptions)
        event_texts_en = [translate_vi_to_en(ev.strip()) for ev in event_descriptions]

        # Encode N events → [N, D] L2-normalized
        ev_matrix: np.ndarray = self.encoder.encode_text(event_texts_en)

        # Encode overall_description (tuỳ chọn — None được xử lý an toàn)
        overall_vec: Optional[np.ndarray] = None
        if overall_description and overall_description.strip():
            overall_en  = translate_vi_to_en(overall_description.strip())
            overall_enc = self.encoder.encode_text([overall_en])
            overall_vec = overall_enc[0]
            logger.info("Overall description boost enabled: %r", overall_description[:80])

        target_vector_name = "clip" if ev_matrix.shape[1] == 1280 else "jina"

        # ══ TẦNG 1: Gom video ứng viên ═══════════════════════════════════════
        candidate_video_ids = self._stage1_candidate_videos(
            ev_matrix=ev_matrix,
            overall_vec=overall_vec,
            target_vector_name=target_vector_name,
            top_videos=max(top_k_videos, self._DP_TOP_VIDEOS),
            ocr_query=ocr_query,
            asr_query=asr_query,
        )
        if not candidate_video_ids:
            return {"ok": False, "error": "Không tìm thấy video ứng viên phù hợp trong cơ sở dữ liệu"}

        logger.info("Stage 1: %d candidates: %s", len(candidate_video_ids), candidate_video_ids[:5])

        # ══ TẦNG 2: Viterbi DP ═══════════════════════════════════════════════
        ranked_videos, video_matrices_cache = self._stage2_viterbi(
            candidate_video_ids=candidate_video_ids,
            ev_matrix=ev_matrix,
            target_vector_name=target_vector_name,
        )
        if not ranked_videos:
            return {"ok": False, "error": "Không tìm thấy chuỗi khung hình thỏa mãn tính đơn điệu thời gian"}

        logger.info("Stage 2: top=%s score=%.4f", ranked_videos[0]["video_id"], ranked_videos[0]["score"])

        # ══ TẦNG 3 + PORTFOLIO ════════════════════════════════════════════════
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

        # ══ Định dạng kết quả UI ═════════════════════════════════════════════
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

        # Trích xuất toàn bộ dải khung hình: 15 frames trước E1, 15 frames sau EN và TOÀN BỘ khoảng giữa [E1, EN]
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
            "stage1_retrieval": {
                "selected_video_id": selected_vid,
                "candidate_videos": [
                    {"video_id": r["video_id"], "score": r["score"], "coverage": r["coverage"]}
                    for r in ranked_videos[:top_k_videos]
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
