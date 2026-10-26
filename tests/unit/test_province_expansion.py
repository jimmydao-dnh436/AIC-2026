from unittest.mock import Mock
import pytest
from app.application.services.province_expansion_service import PROVINCES, resolve_province_query, visual_variants, fuse_visual_variants, comparison_only_mention
from tests.unit.test_cross_temporal import service, frame, memory_repo


@pytest.mark.parametrize('current,former', list(PROVINCES.items()))
def test_all_23_new_provinces_expand_without_event_keywords(current, former):
    plan = resolve_province_query(f'Tìm cảnh sinh hoạt tại {current}', use_llm=False)
    assert set(former) <= {e['designation'] for e in plan['historical_entities']}
    assert plan['resolver_source'] == 'province_catalog'


def test_old_names_and_pre_merger_queries_do_not_expand_to_unrelated_constituents():
    assert resolve_province_query('Cảnh sinh hoạt ở Phú Yên', use_llm=False)['historical_entities'] == []
    plan = resolve_province_query('Tư liệu TP.HCM năm 1970', use_llm=False)
    assert 'Bình Dương' not in {e['designation'] for e in plan['historical_entities']}
    assert 'Sài Gòn' in {e['designation'] for e in plan['historical_entities']}


def test_unaccented_input_and_separate_visual_queries_preserve_action():
    query = 'Nguoi dan che dua o Vinh Long hien nay'
    plan = resolve_province_query(query, use_llm=False)
    variants = visual_variants(query, plan)
    assert variants[0] == query
    assert any('Bến Tre' in v and 'che dua' in v for v in variants)
    assert any('Trà Vinh' in v and 'che dua' in v for v in variants)
    assert not any('Bến Tre' in v and 'Trà Vinh' in v for v in variants)


def test_targeted_evidence_recovers_candidate_not_in_global_topk():
    frames = [frame(1, ocr_text='Bến Tre'), frame(2, ocr_text='Bến Tre'), frame(3, ocr_text='khác')]
    svc, _ = service(frames, [(2, .95), (3, .9), (1, .1)])
    svc.mongo_repo.search_ocr = Mock(return_value=[{**frames[0], 'lexical_score': 1.0}])
    results = svc.search(query1='Thu hoạch dừa tại Vĩnh Long', cross_temporal_mode='province_expansion')
    found = next(r for r in results if r['idx'] == 2)
    assert found['ocr_evidence']['designation'] == 'Bến Tre'
    assert results[0]['idx'] == 2


def test_asr_proximity_is_explicit_and_never_propagated_to_whole_video():
    frames = [frame(1, frame_stamp=10, fps=25), frame(2, frame_stamp=20, fps=25), frame(3, frame_stamp=200, fps=25)]
    repo = memory_repo(frames, [{'video_id': 'v1', 't_start': 8, 't_end': 12, 'text': 'Tại Bến Tre'}])
    evidence = repo.candidate_name_evidence(frames, [('Bến Tre', 1)])
    assert evidence[1]['asr_evidence']['scope'] == 'frame'
    assert evidence[2]['asr_evidence']['scope'] == 'nearby'
    assert evidence[2]['asr_evidence']['distance_seconds'] == 8
    assert evidence[2]['asr_evidence']['weighted_score'] < evidence[1]['asr_evidence']['weighted_score']
    assert 3 not in evidence


def test_practical_mode_reuses_empty_json_and_keeps_constraints(monkeypatch):
    monkeypatch.setattr('app.application.services.hybrid_search_service.resolve_province_query', Mock(side_effect=AssertionError('Unexpected resolver')))
    svc, _ = service([frame(1, objects=['car']), frame(2, objects=['cat'])], [(2, .99), (1, .9)])
    results = svc.search(query1='car', custom_resolution={'visual_context':'car','historical_entities':[]},
                         objects=['car'], cross_temporal_mode='province_expansion')
    assert [d['idx'] for d in results] == [1]


def test_near_duplicates_do_not_fill_top_results():
    frames = [frame(1, frame_stamp=10), frame(2, frame_stamp=11), frame(3, frame_stamp=20)]
    svc, _ = service(frames, [(1, .9), (2, .89), (3, .8)])
    results = svc.search(query1='cảnh', cross_temporal_mode='province_expansion', skip_llm=True)
    assert [r['idx'] for r in results] == [1, 3]


def test_generic_scene_cannot_win_by_repeated_alias_votes():
    original = [(2, .9), (1, .8)]
    context = [(1, .9), (2, .8)]
    alias = [(2, .9), (1, .8)]
    ranked, _ = fuse_visual_variants([original, context, alias, alias], [.8, 1, .85, .85])
    assert ranked[0] == 1


def test_landmark_rules_are_not_mislabeled_as_province_catalog():
    plan = resolve_province_query('Khách tham quan Hội trường Thống Nhất', use_llm=False)
    assert plan['resolver_source'] == 'local_rules'


@pytest.mark.parametrize('query', ['Tư liệu về Chủ tịch Hồ Chí Minh', 'Cảnh tượng Bác Hồ Chí Minh'])
def test_person_name_is_not_expanded_as_a_province(query):
    assert resolve_province_query(query, use_llm=False)['historical_entities'] == []


def test_comparative_place_reference_is_not_location_evidence():
    assert comparison_only_mention('tại tỉnh Kiên Giang dân tộc Khmer đứng thứ ba sau tỉnh Sóc Trăng và Trà Vinh', 'Sóc Trăng')
    assert not comparison_only_mention('ngôi chùa tại tỉnh Sóc Trăng', 'Sóc Trăng')
    assert not comparison_only_mention('so với Kiên Giang, tại tỉnh Sóc Trăng có chùa này', 'Sóc Trăng')
    assert not comparison_only_mention('sau tỉnh Sóc Trăng. Cảnh quay tại Sóc Trăng.', 'Sóc Trăng')


def test_comparison_does_not_promote_wrong_province_scene():
    svc, _ = service([frame(1), frame(2, asr_text='tại tỉnh Kiên Giang đứng thứ ba sau tỉnh Sóc Trăng')], [(1,.99),(2,.7)])
    results = svc.search(query1='Ngôi chùa Khmer ở Cần Thơ', cross_temporal_mode='province_expansion')
    assert results[0]['idx'] == 1
    assert 'asr_evidence' not in next(r for r in results if r['idx'] == 2)
