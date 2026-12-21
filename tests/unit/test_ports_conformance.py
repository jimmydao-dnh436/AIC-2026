# ruff: noqa: E501 - long literal import lines are intentional test data
"""Port conformance and moved-adapter-code tests (no live Mongo/Qdrant needed)."""
from types import SimpleNamespace

from app.domain.ports.embedding_port import QueryEncodingPort
from app.domain.ports.metadata_repository_port import MetadataRepositoryPort
from app.domain.ports.vector_store_port import VectorStorePort
from app.infrastructure.embedding.encoders import EncoderToolkit
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore


def test_adapters_implement_their_ports_completely() -> None:
    """Subclasses of an ABC with no abstract methods left are instantiable (checked without __init__)."""
    assert issubclass(MongoMetadataRepository, MetadataRepositoryPort)
    assert issubclass(QdrantVectorStore, VectorStorePort)
    assert issubclass(EncoderToolkit, QueryEncodingPort)
    for adapter in (MongoMetadataRepository, QdrantVectorStore, EncoderToolkit):
        assert not adapter.__abstractmethods__, adapter


class _Cursor(list):
    def __init__(self, docs):
        super().__init__(docs)
        self.limit_arg = None

    def limit(self, n):
        self.limit_arg = n
        return self


class _AsrCollection:
    def __init__(self, docs):
        self.docs = docs
        self.calls = []

    def find(self, query, projection):
        self.calls.append((query, projection))
        return _Cursor(self.docs)


def _repo(asr_collection=None, db=None) -> MongoMetadataRepository:
    repo = MongoMetadataRepository.__new__(MongoMetadataRepository)  # skip __init__: no connection
    repo.asr_collection = asr_collection
    repo.db = db
    return repo


def test_asr_segments_single_video_filter_and_limit() -> None:
    col = _AsrCollection([{"_id": "s1", "video_id": "v1"}])
    segs = _repo(col).asr_segments_for_video_ranges({"v1": [10.0, 20.0]}, 15.0, 500)
    assert segs == [{"_id": "s1", "video_id": "v1"}]
    query, projection = col.calls[0]
    assert query == {"video_id": "v1", "t_start": {"$lte": 35.0}, "t_end": {"$gte": 0.0}}
    assert projection["text"] == 1 and projection["_id"] == 1


def test_asr_segments_multi_video_uses_or_and_clamps_lower_bound() -> None:
    col = _AsrCollection([])
    _repo(col).asr_segments_for_video_ranges({"v1": [40.0, 50.0], "v2": [1.0, 2.0]}, 15.0, 5)
    query, _ = col.calls[0]
    assert query["$or"] == [
        {"video_id": "v1", "t_start": {"$lte": 65.0}, "t_end": {"$gte": 25.0}},
        {"video_id": "v2", "t_start": {"$lte": 17.0}, "t_end": {"$gte": 0.0}},
    ]


def test_asr_segments_falls_back_to_db_asr_and_returns_none_without_collection() -> None:
    col = _AsrCollection([{"_id": 1}])
    assert _repo(None, db={"asr": col}).asr_segments_for_video_ranges({"v": [0.0, 1.0]}, 1.0, 1) == [{"_id": 1}]
    assert _repo(None, db=None).asr_segments_for_video_ranges({"v": [0.0, 1.0]}, 1.0, 1) is None


class _FakeQdrantClient:
    def __init__(self, groups=None, error=None):
        self.groups, self.error, self.calls = groups or [], error, []

    def query_points_groups(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(groups=[SimpleNamespace(id=g) for g in self.groups])


def _store(client) -> QdrantVectorStore:
    store = QdrantVectorStore.__new__(QdrantVectorStore)  # skip __init__: no connection
    store.client = client
    return store


def test_group_search_video_ids_returns_ordered_string_ids() -> None:
    client = _FakeQdrantClient(groups=["L01_V001", 7])
    assert _store(client).group_search_video_ids([0.1], "jina", 5) == ["L01_V001", "7"]
    assert client.calls == [{
        "collection_name": "aic2026_keyframes", "query": [0.1], "using": "jina",
        "group_by": "video_id", "group_size": 1, "limit": 5,
    }]


def test_group_search_video_ids_none_when_unavailable_or_failing() -> None:
    assert _store(None).group_search_video_ids([0.1], "jina", 5) is None
    assert _store(_FakeQdrantClient(error=RuntimeError("boom"))).group_search_video_ids([0.1], "jina", 5) is None
