"""Unit test cho encoders, translation, và fusion logic."""
import numpy as np
from app.infrastructure.embedding.encoders import (
    topk_fusion, _semantic_hash_projection, BEiT3Encoder, ClipEncoder
)


def test_topk_fusion_logic() -> None:
    # 2 query variants, each returned 3 results
    sims = np.array([
        [0.9, 0.8, 0.5],
        [0.85, 0.7, 0.4]
    ])
    ids = np.array([
        [101, 102, 103],
        [102, 104, 105]
    ])
    top_ids, top_sims = topk_fusion(sims, ids, k=3)
    assert len(top_ids) == 3
    assert top_ids[0] == 101  # highest similarity 0.9
    assert 102 in top_ids


def test_semantic_hash_projection() -> None:
    queries = ["diễn giả phát biểu", "cuộc họp báo ngoài trời"]
    vecs_1024 = _semantic_hash_projection(queries, dim=1024)
    assert vecs_1024.shape == (2, 1024)
    # Check L2 normalization
    norms = np.linalg.norm(vecs_1024, axis=1)
    assert np.allclose(norms, [1.0, 1.0], atol=1e-5)

    vecs_1280 = _semantic_hash_projection(queries, dim=1280)
    assert vecs_1280.shape == (2, 1280)
    norms_1280 = np.linalg.norm(vecs_1280, axis=1)
    assert np.allclose(norms_1280, [1.0, 1.0], atol=1e-5)


def test_encoders_encode_text() -> None:
    b_encoder = BEiT3Encoder()
    c_encoder = ClipEncoder()

    b_vecs = b_encoder.encode_text(["test query"])
    assert b_vecs.shape == (1, 1024)

    c_vecs = c_encoder.encode_text(["test query"])
    assert c_vecs.shape == (1, 1280)
