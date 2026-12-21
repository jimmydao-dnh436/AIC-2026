import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, AsyncMock

import pytest

from app.application.services.cross_temporal_service import resolve_cross_temporal_query, _validate_resolution
from app.application.services.hybrid_search_service import HybridSearchService, _conditional_rrf
from app.domain.lexical_matching import lexical_score
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository


def memory_repo(frames=(), spans=()):
    repo = MongoMetadataRepository.__new__(MongoMetadataRepository)
    repo.collection = repo.asr_collection = repo.db = None
    repo._memory_store = {f["idx"]: f for f in frames}
    repo._memory_asr_store = list(spans)
    return repo


def frame(idx, **kwargs):
    return dict(idx=idx, video_id="v1", frame_id=idx * 10, **kwargs)


def service(frames, visual, spans=()):
    repo = memory_repo(frames, spans)
    store = SimpleNamespace(
        get_payload_by_indices=lambda ids: [dict(repo._memory_store[i]) for i in reversed(ids) if i in repo._memory_store],
        keyframes_for_asr_span=lambda span, limit: [],
    )
    vector = SimpleNamespace(qdrant_store=store, search=Mock(return_value=visual))
    return HybridSearchService(repo, store, vector), vector


EXPECTED = ["Ninh Thuận", "Ninh Thuận", "Phú Yên", "Quảng Nam", "Bình Phước",
            "Bình Dương", "Vũng Tàu", "Hậu Giang", "Bạc Liêu", "Bến Tre",
            "Kiên Giang", "Sài Gòn", "Dinh Độc Lập", None]
QUERY_SET = Path(__file__).resolve().parents[2] / "experiments/cross_temporal/query_set.md"
QUERIES = re.findall(r"(?m)^\s*> (Tìm .+)$", QUERY_SET.read_text(encoding="utf-8-sig"))


@pytest.mark.parametrize("query,expected", list(zip(QUERIES, EXPECTED)))
def test_pilot_routing_plans(query, expected):
    result = resolve_cross_temporal_query(query, use_llm=False)
    if expected:
        assert expected in [e["designation"] for e in result["historical_entities"]]
        assert expected not in result["visual_context"]
        for e in result["historical_entities"]:
            assert e["source_entity"] not in result["visual_context"]
    else:
        assert result == {"visual_context": query, "historical_entities": []}


def test_all_fourteen_pilot_queries_are_exercised():
    assert len(QUERIES) == 14


@pytest.mark.parametrize("plan", [
    {"visual_context": "query", "historical_entities": []},
    {"broken": True},
    {},
])
def test_imported_plans_never_call_resolver_even_when_empty_or_invalid(monkeypatch, plan):
    resolver = Mock(side_effect=AssertionError("Unexpected paid resolver call"))
    monkeypatch.setattr("app.application.services.hybrid_search_service.resolve_cross_temporal_query", resolver)
    svc, vector = service([frame(1)], [(1, .9)])
    svc.search(query1="query", skip_llm=False, custom_resolution=plan)
    resolver.assert_not_called()
    assert vector.search.call_args.kwargs["query"] == "query"


def test_no_results_does_not_retain_previous_resolution():
    svc, _ = service([frame(1)], [(1, .9)])
    svc.search(query1="query", cross_temporal_mode="original")
    assert svc.last_resolution is not None
    svc.search(query1="other", k=0)
    assert svc.last_resolution is None


@pytest.mark.parametrize("query", ["Nhà máy ở TP.HCM", "Hà Nội thập niên 1960", "Cảnh đường phố Sài Gòn"])
def test_no_context_does_not_guess_historical_entity(query):
    assert resolve_cross_temporal_query(query, use_llm=False) == {"visual_context": query, "historical_entities": []}


def test_valid_empty_llm_answer_is_not_overridden(monkeypatch):
    from google import genai
    client = Mock()
    client.__enter__ = Mock(return_value=client)
    client.__exit__ = Mock(return_value=False)
    client.models.generate_content.return_value = SimpleNamespace(text=json.dumps({"historical_entities": []}))
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(genai, "Client", Mock(return_value=client))
    assert resolve_cross_temporal_query(QUERIES[0])["historical_entities"] == []


def test_invalid_confidences_and_duplicates_are_sanitized():
    result = _validate_resolution({"visual_context": "người thợ làm gốm", "historical_entities": [
        {"designation": "Ninh Thuận", "confidence": float("nan")},
        {"designation": "Ninh Thuận", "confidence": 1.5},
        {"designation": "Ninh Thuận", "confidence": .7},
        {"designation": "Ninh Thuận", "confidence": .9},
        {"designation": "không chắc", "confidence": .2}, "bad"]}, "query")
    assert len(result["historical_entities"]) == 1
    assert result["historical_entities"][0]["confidence"] == .9


@pytest.mark.parametrize("text,score", [("tại PHU YEN hôm nay", 1), ("Phú Yên", 1),
    ("Phú Yê", .8), ("Phú Yênn", .8), ("Phú Xên", .8), ("Phú rất yên bình", 0),
    ("Phú Thọ và Hưng Yên", 0), ("xPhú Yênz", 0)])
def test_whole_name_folding_and_one_edit(text, score):
    assert lexical_score("Phú Yên", text) == score


def test_local_ocr_does_not_search_web_metadata_or_split_entity_words():
    repo = memory_repo([frame(1, ocr_text="Phú Thọ"), frame(2, text_description="Phú Yên"),
                        frame(3, ocr_text="PHU YEN"), frame(4, ocr_text="Phú Yê")])
    assert [d["idx"] for d in repo.search_ocr("Phú Yên")] == [3, 4]


def test_atlas_results_are_validated_as_whole_names_before_limit():
    repo = memory_repo()
    collection = Mock()
    collection.aggregate.return_value = [frame(1, ocr_text="Phú Thọ và Hưng Yên"),
                                         frame(2, ocr_text="PHU YEN")]
    repo.collection = collection
    assert [d["idx"] for d in repo.search_ocr("Phú Yên", limit=1)] == [2]
    collection.find.assert_not_called()


def test_asr_maps_all_frames_in_span_and_preserves_zero_and_fps():
    repo = memory_repo([frame(0), frame(1), frame(2), frame(3)], [
        {"video_id": "v1", "frame_start": 0, "frame_end": 20, "text": "Phú Yên"}])
    assert [d["idx"] for d in repo.search_asr("Phú Yên")] == [0, 1, 2]
    repo._memory_asr_store = [{"video_id": "v1", "t_start": 0, "t_end": 1, "text": "Phú Yên"}]
    repo._memory_store = {0: frame(0, fps=30), 3: frame(3, fps=30), 4: frame(4, fps=30)}
    assert [d["idx"] for d in repo.search_asr("Phú Yên")] == [0, 3]


def test_asr_recovers_qdrant_only_frames_without_arbitrary_nearest_frame():
    repo = memory_repo([], [{"video_id": "v1", "frame_start": 10, "frame_end": 20, "text": "Phú Yên"}])
    assert repo.search_asr("Phú Yên") == []
    result = repo.search_asr("Phú Yên", keyframe_provider=lambda span, limit: [frame(1), frame(2), frame(99)])
    assert [d["idx"] for d in result] == [1, 2]


def test_name_confidence_is_applied_per_match_with_max_not_sum():
    svc, _ = service([frame(1, ocr_text="Tên A"), frame(2, ocr_text="Tên B"), frame(3, ocr_text="Tên A, Tên B")], [])
    ids, evidence = svc._lexical_rank([("Tên A", .7), ("Tên B", .95)], "ocr", 10, None)
    assert ids.index(2) < ids.index(1)
    assert evidence[3]["ocr_evidence"]["weighted_score"] == .95


def test_routing_fusion_evidence_and_payload_order():
    svc, vector = service([frame(1), frame(2, ocr_text="Ninh Thuận")], [(1, .99), (2, .7)])
    results = svc.search(query1=QUERIES[0], skip_llm=True)
    assert "Khánh Hòa" not in vector.search.call_args.kwargs["query"]
    assert "Ninh Thuận" not in vector.search.call_args.kwargs["query"]
    assert [d["idx"] for d in results] == [2, 1]
    assert results[0]["ocr_evidence"]["designation"] == "Ninh Thuận"


def test_empty_and_lexical_only_requests_do_not_crash():
    svc, _ = service([frame(1, ocr_text="Phú Yên")], [])
    assert svc.search() == []
    assert svc.search(text="Phú Yên")[0]["idx"] == 1


def test_unsupported_name_match_does_not_overpower_visual_event():
    scores = _conditional_rrf([1], [2], [2])
    assert scores[1] > scores[2]
    assert _conditional_rrf([1, 2], [2], [2])[2] > _conditional_rrf([1, 2], [2], [2])[1]


def test_partial_qdrant_payloads_and_blacklist_do_not_lose_mongo_results():
    svc, vector = service([frame(1), frame(2), frame(3)], [(1, .9), (2, .8), (3, .7)])
    vector.qdrant_store.get_payload_by_indices = lambda ids: [frame(3)]
    assert [d["idx"] for d in svc.search(query1="cảnh", k=2, exclude_indices={1})] == [2, 3]


def test_temporal_fuzzy_scoring_has_no_uninitialized_variables():
    svc, _ = service([frame(1, ocr_text="Phú Yên")], [(1, .9)])
    assert svc.search(text="Phú Yên", temporal_fuzzy=1)[0]["idx"] == 1


def test_metadata_constraints_filter_all_sources():
    svc, _ = service([frame(1, objects=["car"], detection=["red"]),
                      frame(2, objects=["cat"], detection=["red"], ocr_text="Phú Yên"),
                      frame(3, objects=["car"], detection=["blue"])], [(1, .9), (2, .8), (3, .7)])
    assert [d["idx"] for d in svc.search(query1="cảnh", text="Phú Yên", objects=["car"], detection=["red"])] == [1]


def test_baseline_modes_and_no_network_option(monkeypatch):
    svc, vector = service([frame(1)], [(1, .9)])
    svc.search(query1=QUERIES[0], cross_temporal_mode="original")
    assert vector.search.call_args.kwargs["query"] == QUERIES[0]
    svc.search(query1=QUERIES[0], cross_temporal_mode="global_expansion", skip_llm=True)
    assert "Khánh Hòa" in vector.search.call_args.kwargs["query"]
    assert "Ninh Thuận" in vector.search.call_args.kwargs["query"]


@pytest.mark.asyncio
async def test_api_keeps_evidence_and_ranking():
    from app.handler.router import search_main
    from app.application.services.reranking_service import RerankingService
    svc, vector = service([frame(1), frame(2, ocr_text="Ninh Thuận")], [(1, .99), (2, .7)])
    request = SimpleNamespace(json=AsyncMock(return_value={"query_text": QUERIES[0], "skip_llm": True, "top_k": 2}))
    result = await search_main(request=request, hybrid_service=svc, vector_service=vector,
                              ocr_service=Mock(), asr_service=Mock(), similar_service=Mock(),
                              reranking_service=RerankingService())
    assert result["results"][0]["point_id"] == "2"
    assert result["results"][0]["payload"]["ocr_evidence"]["designation"] == "Ninh Thuận"


@pytest.mark.asyncio
async def test_explicit_asr_mode_honors_metadata_constraints():
    from app.handler.router import search_main
    from app.application.services.reranking_service import RerankingService
    svc, vector = service([frame(1, objects=["car"], asr_text="Phú Yên"),
                           frame(2, objects=["cat"], asr_text="Phú Yên")], [])
    request = SimpleNamespace(json=AsyncMock(return_value={"mode": "asr", "query_text": "Phú Yên", "objects": ["car"]}))
    result = await search_main(request=request, hybrid_service=svc, vector_service=vector,
                              ocr_service=Mock(), asr_service=Mock(), similar_service=Mock(),
                              reranking_service=RerankingService())
    assert [r["point_id"] for r in result["results"]] == ["1"]


def test_normalizer_preserves_frame_zero():
    from app.handler.router import _normalize_doc
    assert _normalize_doc({"idx": 123, "frame_id": 0})["frame_id"] == 0


def test_custom_resolution_bypasses_resolver():
    svc, vector = service([frame(1, ocr_text="Hậu Giang")], [(1, .99)])
    custom = {
        "visual_context": "vườn trầu lá xanh mướt",
        "historical_entities": [{"designation": "Hậu Giang", "confidence": 0.95, "source_entity": "Cần Thơ", "relation_type": "merged-into"}]
    }
    res = svc.search(query1="Tìm vườn trầu Cần Thơ", custom_resolution=custom, skip_llm=True)
    assert svc.last_resolution["visual_context"] == "vườn trầu lá xanh mướt"
    assert svc.last_resolution["historical_entities"][0]["designation"] == "Hậu Giang"
    assert res[0]["ocr_evidence"]["designation"] == "Hậu Giang"


@pytest.mark.asyncio
async def test_resolve_search_query_endpoint():
    from app.handler.router import resolve_search_query
    request = SimpleNamespace(json=AsyncMock(return_value={"query_text": "Tìm vườn trầu tại Cần Thơ 15 năm", "skip_llm": True}))
    plan = await resolve_search_query(request)
    assert any(e["designation"] == "Hậu Giang" for e in plan["historical_entities"])

