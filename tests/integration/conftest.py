"""Fixtures dùng chung cho integration test — dùng implementation THẬT
(QdrantVectorRepository, ToyEmbedder), chỉ thay QdrantClient trỏ vào chế độ
in-memory (":memory:") để chạy không cần Docker. Set biến môi trường
QDRANT_URL trước khi chạy pytest để nhắm vào Qdrant server thật.
"""
import os
import pytest
from dependency_injector import providers
from qdrant_client import QdrantClient

from app.container import Container
from app.repository.vector_repository import QdrantVectorRepository

VECTOR_SIZE = 768


class ToyEmbedder:
    """Toy embedder for integration tests."""
    def encode(self, text: str) -> list[float]:
        # Deterministic dummy vector
        v = [0.0] * VECTOR_SIZE
        v[0] = float(len(text))
        v[1] = 1.0
        return v


@pytest.fixture()
def qdrant_client() -> QdrantClient:
    url = os.getenv("QDRANT_URL")
    if url:
        return QdrantClient(url=url)
    return QdrantClient(location=":memory:")


@pytest.fixture()
def embedder() -> ToyEmbedder:
    return ToyEmbedder()


@pytest.fixture()
def vector_repository(qdrant_client: QdrantClient) -> QdrantVectorRepository:
    return QdrantVectorRepository(client=qdrant_client, vector_size=VECTOR_SIZE)


@pytest.fixture()
def container(qdrant_client: QdrantClient) -> Container:
    """Container đã override qdrant_store sang in-memory."""
    c = Container()
    c.qdrant_url.override(providers.Object(None))
    yield c
    c.unwire()
    c.reset_override()
