"""Integration test cho API Endpoints (/health, /videos, /search, /qa/answer, /trake/align)."""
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


def test_list_videos(container: Container) -> None:
    client = _make_client(container)
    resp = client.get("/videos")
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("ok") is True
    assert "video_ids" in data


def test_search_kis_text(container: Container) -> None:
    client = _make_client(container)
    resp = client.post(
        "/search",
        json={
            "query_text": "người lái xe ô tô",
            "mode": "text",
            "task_type": "kis",
            "top_k": 5,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("ok") is True
    assert "results" in data


def test_search_hybrid_with_ocr(container: Container) -> None:
    client = _make_client(container)
    resp = client.post(
        "/search",
        json={
            "query_text": "họp báo",
            "ocr_query": "VINH PHU",
            "mode": "hybrid",
            "task_type": "kis",
            "top_k": 5,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("ok") is True
    assert "results" in data


def test_trake_align_endpoint(container: Container) -> None:
    client = _make_client(container)
    resp = client.post(
        "/trake/align",
        json={
            "event_descriptions": [
                "một người đi bộ",
                "người đó bước vào xe hơi",
                "xe hơi di chuyển rời đi",
            ],
            "top_k_videos": 3,
            "max_submissions": 10,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "ok" in data
