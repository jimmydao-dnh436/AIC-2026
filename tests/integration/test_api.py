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


def test_search_with_exclude_point_ids(container: Container) -> None:
    client = _make_client(container)
    resp = client.post(
        "/search",
        json={
            "query_text": "người đi bộ",
            "mode": "text",
            "task_type": "kis",
            "top_k": 5,
            "exclude_point_ids": ["101", "102"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("ok") is True
    assert "results" in data
    assert data.get("query_info", {}).get("excluded_count") == 2


def test_qa_answer_with_exclude_point_ids(container: Container) -> None:
    client = _make_client(container)
    resp = client.post(
        "/qa/answer",
        json={
            "question": "Biển số xe là gì?",
            "top_k": 5,
            "exclude_point_ids": ["999"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "ok" in data
    assert "results" in data


def test_search_hide_all_current_frames(container: Container) -> None:
    client = _make_client(container)
    # Lần 1: Search bình thường
    resp1 = client.post(
        "/search",
        json={
            "query_text": "người đi bộ",
            "mode": "text",
            "task_type": "kis",
            "top_k": 3,
        },
    )
    assert resp1.status_code == 200
    initial_results = resp1.json().get("results", [])
    initial_ids = [str(r.get("point_id") or r.get("idx")) for r in initial_results if r.get("point_id") or r.get("idx")]

    # Lần 2: Ẩn tất cả frame của lần 1
    resp2 = client.post(
        "/search",
        json={
            "query_text": "người đi bộ",
            "mode": "text",
            "task_type": "kis",
            "top_k": 3,
            "exclude_point_ids": initial_ids,
        },
    )
    assert resp2.status_code == 200
    new_results = resp2.json().get("results", [])
    new_ids = [str(r.get("point_id") or r.get("idx")) for r in new_results]
    for prev_id in initial_ids:
        assert prev_id not in new_ids

