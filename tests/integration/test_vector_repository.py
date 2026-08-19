"""Integration test cho QdrantVectorStore với Named Vectors (Jina / CLIP / BEiT-3)."""
import numpy as np
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore


def test_qdrant_vector_store_vector_search() -> None:
    store = QdrantVectorStore()
    dummy_vec = [0.01] * 1024
    results = store.vector_search(query_vector=dummy_vec, k=5, model_name="jina")
    assert isinstance(results, list)
    if results:
        idx, sim = results[0]
        assert isinstance(idx, int)
        assert isinstance(sim, float)


def test_qdrant_vector_store_get_payload() -> None:
    store = QdrantVectorStore()
    payloads = store.get_payload_by_indices([0, 100, 200])
    assert isinstance(payloads, list)
    if payloads and payloads[0]:
        assert "video_id" in payloads[0]
        assert "frame_id" in payloads[0]


def test_qdrant_vector_store_video_matrix() -> None:
    store = QdrantVectorStore()
    frame_ids, orders, payloads, V = store.video_matrix("L21_V001", using="jina")
    assert isinstance(frame_ids, list)
    assert isinstance(orders, list)
    assert isinstance(payloads, list)
    assert isinstance(V, np.ndarray)
