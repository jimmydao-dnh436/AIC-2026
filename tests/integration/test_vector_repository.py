from app.repository.vector_repository import QdrantVectorRepository
from .conftest import ToyEmbedder


def test_upsert_then_set_payload_merges_fields(
    vector_repository: QdrantVectorRepository, embedder: ToyEmbedder
) -> None:
    point_id = "11111111-1111-1111-1111-111111111111"
    vector = embedder.encode("diễn giả áo đỏ")

    vector_repository.upsert_vector(
        point_id=point_id,
        vector=vector,
        payload={"video_id": "L01_V001", "frame_id": 1500, "metadata_ready": False},
    )
    vector_repository.set_payload(
        point_id=point_id,
        payload={"objects": ["person"], "metadata_ready": True},
    )

    results = vector_repository.hybrid_search(query_vector=vector, must_filters=None, top_k=5)
    matched = next(r for r in results if r["id"] == point_id)

    assert matched["payload"]["video_id"] == "L01_V001"
    assert matched["payload"]["objects"] == ["person"]
    assert matched["payload"]["metadata_ready"] is True


def test_hybrid_search_filters_by_payload(
    vector_repository: QdrantVectorRepository, embedder: ToyEmbedder
) -> None:
    id_a = "11111111-1111-1111-1111-111111111111"
    id_b = "22222222-2222-2222-2222-222222222222"
    vec = embedder.encode("một cảnh bất kỳ")
    vector_repository.upsert_vector(id_a, vec, {"video_id": "V1", "metadata_ready": True})
    vector_repository.upsert_vector(id_b, vec, {"video_id": "V2", "metadata_ready": False})

    results = vector_repository.hybrid_search(
        query_vector=vec, must_filters={"metadata_ready": True}, top_k=10
    )

    ids = [r["id"] for r in results]
    assert id_a in ids
    assert id_b not in ids


def test_bulk_upsert_loads_many_points_at_once(
    vector_repository: QdrantVectorRepository, embedder: ToyEmbedder
) -> None:
    import uuid

    points = [
        {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"L09_V000:{i}")),
            "vector": embedder.encode(f"keyframe số {i}"),
            "payload": {"video_id": "L09_V000", "frame_id": i, "metadata_ready": True},
        }
        for i in range(20)
    ]

    vector_repository.bulk_upsert(points)

    results = vector_repository.hybrid_search(
        query_vector=points[0]["vector"], must_filters=None, top_k=20
    )
    assert len(results) == 20
