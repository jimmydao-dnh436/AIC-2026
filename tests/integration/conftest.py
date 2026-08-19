"""Fixtures dùng chung cho integration test — dùng implementation nhẹ và an toàn."""
import os
import pytest
import numpy as np
from unittest.mock import MagicMock, patch
from dependency_injector import providers
from qdrant_client import QdrantClient

from app.container import Container
from app.repository.vector_repository import QdrantVectorRepository

VECTOR_SIZE = 768


class ToyEmbedder:
    """Toy embedder for integration tests."""
    def encode(self, text: str) -> list[float]:
        v = [0.0] * VECTOR_SIZE
        v[0] = float(len(text))
        v[1] = 1.0
        return v

    def encode_text(self, queries: list[str]) -> np.ndarray:
        return np.ones((len(queries), 1024), dtype=np.float32)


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


@pytest.fixture(autouse=True)
def mock_all_encoders():
    """Tự động mock các model transformer nặng để test chạy siêu nhanh mà không tốn RAM."""
    mock_enc = MagicMock()
    mock_enc.encode_text.side_effect = lambda queries: np.ones((len(queries), 1024), dtype=np.float32)

    with patch("app.infrastructure.embedding.encoders.get_encoder", return_value=mock_enc), \
         patch("app.application.services.vector_search_service.get_encoder", return_value=mock_enc), \
         patch("app.application.services.trake_alignment_service.get_encoder", return_value=mock_enc):
        yield mock_enc


@pytest.fixture()
def container(qdrant_client: QdrantClient) -> Container:
    """Container đã override qdrant_store sang in-memory."""
    c = Container()
    c.qdrant_url.override(providers.Object(None))
    yield c
    c.unwire()
    c.reset_override()
