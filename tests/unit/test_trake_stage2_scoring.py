"""Characterization test for TRAKEAlignmentService._stage2_viterbi scoring.

Pins the OCR/ASR bonus arithmetic (multiplier, additive term, low-dp discount)
so the constants behind it can be given names without changing results.
"""
from unittest.mock import MagicMock

import numpy as np
import pytest

from app.application.services.trake_alignment_service import TRAKEAlignmentService


def _service_with_video(sim_rows: list[list[float]]) -> TRAKEAlignmentService:
    """Build a service whose single video yields the given event x frame similarity."""
    qdrant = MagicMock()
    n_frames = len(sim_rows[0])
    payloads = [{"frame_stamp": float(10 * t)} for t in range(n_frames)]
    # V is the identity so that ev_matrix @ V.T equals ev_matrix, i.e. sim == sim_rows.
    qdrant.video_matrix.return_value = (
        list(range(100, 100 + n_frames)),
        list(range(n_frames)),
        payloads,
        np.eye(n_frames),
    )
    # Bypass __init__: it would load a real encoder, which stage 2 never touches.
    svc = TRAKEAlignmentService.__new__(TRAKEAlignmentService)
    svc.qdrant_store = qdrant
    return svc


def _run(sim_rows, ocr, asr):
    svc = _service_with_video(sim_rows)
    ranked, _ = svc._stage2_viterbi(
        ["V1"],
        np.array(sim_rows, dtype=float),
        "jina",
        ocr_video_bonus={"V1": ocr} if ocr else None,
        asr_video_bonus={"V1": asr} if asr else None,
    )
    assert len(ranked) == 1
    return ranked[0]


@pytest.mark.parametrize(
    "sim_rows, ocr, asr, expected",
    [
        # Expected tuples are (score, dp_score, ocr_bonus, asr_bonus) captured from the
        # current implementation before any constant was renamed.
        # dp_score ~1.80 (> 0.3): multiplicative boost (1 + 0.15*ocr + 0.15*asr) plus additive bonus.
        ([[0.9, 0.1, 0.1], [0.1, 0.9, 0.1]], 0.0, 0.0, (1.7967, 1.7967, 0.0, 0.0)),
        ([[0.9, 0.1, 0.1], [0.1, 0.9, 0.1]], 0.8, 0.5, (2.2770, 1.7967, 0.2956, 0.1847)),
        # dp_score ~0.20 (<= 0.3): no multiplier, additive bonus is halved.
        ([[0.1, 0.0, 0.0], [0.0, 0.1, 0.0]], 0.8, 0.5, (0.2617, 0.1967, 0.04, 0.025)),
        ([[0.1, 0.0, 0.0], [0.0, 0.1, 0.0]], 0.0, 0.0, (0.1967, 0.1967, 0.0, 0.0)),
    ],
)
def test_stage2_bonus_arithmetic(sim_rows, ocr, asr, expected):
    r = _run(sim_rows, ocr, asr)
    score, dp, ocr_bonus, asr_bonus = expected
    assert r["dp_score"] == pytest.approx(dp, abs=1e-4)
    assert r["score"] == pytest.approx(score, abs=1e-4)
    assert r["ocr_bonus"] == pytest.approx(ocr_bonus, abs=1e-4)
    assert r["asr_bonus"] == pytest.approx(asr_bonus, abs=1e-4)
