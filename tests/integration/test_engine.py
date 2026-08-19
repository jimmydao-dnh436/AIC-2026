"""Integration test cho app/engine.py — kiểm tra create_app() build đúng,
đủ route, và Container wiring đúng (singleton dùng chung giữa các usecase)."""
from fastapi.testclient import TestClient
from app.container import Container
from app.engine import create_app


def test_create_app_registers_all_routes(container: Container) -> None:
    app = create_app(container=container)
    client = TestClient(app)

    assert client.get("/health").status_code != 404
    assert client.get("/videos").status_code != 404
    assert client.post("/search", json={}).status_code != 404
    assert client.post("/qa/answer", json={}).status_code != 404
    assert client.post("/trake/align", json={}).status_code != 404


def test_container_shares_singleton_across_usecases(container: Container) -> None:
    """Các service phải dùng CHUNG 1 QdrantStore instance (Singleton)."""
    v_svc = container.vector_search_service()
    h_svc = container.hybrid_search_service()

    assert v_svc.qdrant_store is h_svc.vector_service.qdrant_store
