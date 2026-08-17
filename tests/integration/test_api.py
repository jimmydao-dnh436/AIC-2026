"""Integration test cấp cao nhất: gọi qua FastAPI TestClient, dùng
create_app(container=...) với Container đã override qdrant_client sang
in-memory."""
from fastapi.testclient import TestClient

from app.container import Container
from app.engine import create_app


def _make_client(container: Container) -> TestClient:
    app = create_app(container=container)
    return TestClient(app)


def test_health(container: Container) -> None:
    client = _make_client(container)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json().get("status") == "ok"


def test_index_then_search_roundtrip(container: Container) -> None:
    client = _make_client(container)

    index_resp = client.post(
        "/index",
        json={
            "idx": 1500,
            "video_id": "L01_V001",
            "frame_id": 1500,
            "text_description": "một diễn giả mặc áo đỏ phát biểu tại họp báo",
            "objects": ["person"],
            "colors": ["red"],
            "ocr_text": "HOP BAO",
        },
    )
    assert index_resp.status_code == 200
    point_id = str(index_resp.json().get("idx") or index_resp.json().get("point_id"))

    search_resp = client.post(
        "/search",
        json={"query_text": "diễn giả áo đỏ họp báo", "video_id_filter": "L01_V001", "top_k": 5},
    )
    assert search_resp.status_code == 200
    results = search_resp.json().get("results") or search_resp.json().get("data", {}).get("results", [])

    assert any(str(r.get("point_id") or r.get("id")) == point_id for r in results)


def test_search_only_returns_fully_indexed_points(container: Container) -> None:
    client = _make_client(container)

    resp = client.post(
        "/index",
        json={"idx": 999999, "video_id": "L03_V999", "frame_id": 1, "text_description": "đã xong cả 2 nhánh"},
    )
    assert resp.status_code == 200
    p_id = str(resp.json().get("idx") or resp.json().get("point_id"))

    search_resp = client.post("/search", json={"query_text": "đã xong cả 2 nhánh", "video_id_filter": "L03_V999", "top_k": 10})
    results = search_resp.json().get("results") or search_resp.json().get("data", {}).get("results", [])
    ids = [str(r.get("point_id") or r.get("id")) for r in results]
    assert p_id in ids

