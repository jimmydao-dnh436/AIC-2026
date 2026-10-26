from collections import OrderedDict
from threading import RLock
from unittest.mock import Mock
import numpy as np
from app.application.services.vector_search_service import VectorSearchService


def service():
    svc = VectorSearchService.__new__(VectorSearchService)
    svc.encoder = Mock()
    svc.encoder.encode_text.side_effect = lambda queries: np.asarray([[len(q), 1] for q in queries], dtype=np.float32)
    svc._query_cache = OrderedDict()
    svc._query_cache_lock = RLock()
    svc.active_model = 'jina'
    svc.qdrant_store = Mock()
    svc.qdrant_store.vector_search.return_value = [(1, .9)]
    return svc


def test_repeat_query_with_new_filter_reuses_embedding_but_queries_database():
    svc = service()
    svc.search('scene', video_id='a')
    svc.search('scene', video_id='b')
    svc.encoder.encode_text.assert_called_once_with(['scene'])
    assert svc.qdrant_store.vector_search.call_count == 2
    assert svc.qdrant_store.vector_search.call_args.kwargs['video_id'] == 'b'


def test_cache_is_bounded_and_does_not_survive_encoder_replacement():
    svc = service()
    for i in range(140):
        svc._encode_queries([f'query {i}'])
    assert len(svc._query_cache) == 128
    old = svc.encoder
    svc.encoder = Mock()
    svc.encoder.encode_text.return_value = np.asarray([[9, 9]], dtype=np.float32)
    assert svc._encode_queries(['query 139']).tolist() == [[9, 9]]
    svc.encoder.encode_text.assert_called_once()
    assert old.encode_text.call_count == 140
