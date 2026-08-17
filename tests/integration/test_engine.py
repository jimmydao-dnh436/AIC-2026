"""Integration test cho app/engine.py — kiểm tra create_app() build đúng,
đủ route, và Container wiring đúng (singleton dùng chung giữa các usecase)."""
from fastapi.testclient import TestClient

from app.container import Container
from app.engine import create_app


def test_create_app_registers_all_routes(container: Container) -> None:
    """Kiểm tra route đã đăng ký bằng cách gọi thử qua TestClient thay vì dò
    cấu trúc nội bộ app.routes — cấu trúc đó thay đổi giữa các version
    FastAPI, gọi thử qua HTTP mới là cách ổn định."""
    app = create_app(container=container)
    client = TestClient(app)

    assert client.get("/health").status_code != 404
    assert client.post("/index", json={}).status_code != 404
    assert client.post("/search", json={}).status_code != 404


def test_container_shares_singleton_across_usecases(container: Container) -> None:
    """Các service phải dùng CHUNG 1 QdrantStore instance (Singleton)."""
    v_svc = container.vector_search_service()
    h_svc = container.hybrid_search_service()

    assert v_svc.qdrant_store is h_svc.vector_service.qdrant_store
