import logging
from typing import Optional, Any
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository
from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore
from app.application.services.vector_search_service import VectorSearchService
from app.application.services.cross_temporal_service import resolve_cross_temporal_query, _validate_resolution
from app.application.services.province_expansion_service import resolve_province_query, visual_variants, fuse_visual_variants, comparison_only_mention

logger = logging.getLogger(__name__)

MIN_FRAME_GAP_SECONDS = 6     # selected frames of one video must be at least this far apart
TEMPORAL_OFFSET_WINDOW = 10   # index offsets scanned when chaining event 1 -> 2 -> 3


class HybridSearchService:
    """Entity-aware visual/OCR/ASR retrieval with metadata constraints."""

    def __init__(
        self,
        mongo_repo: MongoMetadataRepository,
        qdrant_store: QdrantVectorStore,
        vector_service: Optional[VectorSearchService] = None,
    ):
        """Khởi tạo kho lưu trữ MongoDB và dịch vụ tìm kiếm vector Qdrant."""
        self.mongo_repo = mongo_repo
        self.vector_service = vector_service or VectorSearchService(qdrant_store)
        self.last_resolution = None

    def search(
        self, query1=None, query2=None, query3=None, detection=None, objects=None,
        operator="AND", text=None, asr_text=None, temporal_fuzzy=-1, language="Vie",
        model_name="jina", augment=False, video_id=None, k=100, skip_llm=True,
        exclude_indices=None, task_mode="kis", traffic_filter=None,
        cross_temporal_mode="entity_routing",
        custom_resolution=None,
        llm_provider=None,
        llm_model=None,
        llm_api_key=None,
        llm_base_url=None,
    ) -> list[dict[str, Any]]:
        """Paper §3.3–3.4: route -> score each name -> filter -> conditional RRF.

        Modes original/global_expansion are reproducible ablation baselines.
        skip_llm disables the network resolver, not the contextual local fallback.
        Metadata is a hard constraint, never an independent ranked source.
        """
        self.last_resolution = None
        if k <= 0:
            return []
        if cross_temporal_mode == 'province_expansion' and temporal_fuzzy != -1:
            cross_temporal_mode = 'entity_routing'
        if cross_temporal_mode == 'province_expansion':
            return self._search_province(
                query1 or '', query2, query3, text, asr_text, k, model_name, language,
                video_id, objects, detection, operator, traffic_filter, exclude_indices,
                custom_resolution, skip_llm, llm_provider, llm_model, llm_api_key, llm_base_url, task_mode,
            )
        if cross_temporal_mode not in {"original", "global_expansion", "entity_routing"}:
            raise ValueError("Unknown cross_temporal_mode")
        exclude_set = set(exclude_indices or ())
        k_fetch = k + len(exclude_set)
        k_cand_visual = max(600, k_fetch * 6)
        k_cand_lexical = max(200, k_fetch * 3)
        scores, evidence = {}, {}
        store = self.vector_service.qdrant_store

        if temporal_fuzzy != -1:
            fuzzy = self.mongo_repo.fuzzy_search(
                detection=detection, objects=objects, operator=operator,
                text=text, asr_text=asr_text, video_id=video_id, k=k_cand_visual,
            )
            if not fuzzy:
                return []
            lists = []
            for pos, query in enumerate((query1, query2, query3), 1):
                lists.append(fuzzy if pos == temporal_fuzzy else
                             self._retrieve_indices(query, k_cand_visual, model_name, augment, video_id, language) if query else [])
            ranked = _rrf_ranking_temporal(*lists) if lists[0] else fuzzy
        else:
            original = (query1 or "").strip()
            resolution = {"visual_context": original, "historical_entities": []}
            if original and cross_temporal_mode != "original":
                if custom_resolution is not None:
                    try:
                        resolution = _validate_resolution(custom_resolution, original)
                    except Exception as err:
                        # Imported plans must never silently trigger a paid request.
                        logger.warning("Invalid custom_resolution (%s); retaining original query", err)
                else:
                    resolution = resolve_cross_temporal_query(
                        original, use_llm=not skip_llm,
                        provider=llm_provider or "gemini",
                        model=llm_model, api_key=llm_api_key, base_url=llm_base_url
                    )
            self.last_resolution = resolution
            entities = resolution["historical_entities"]
            visual = resolution["visual_context"]
            terms = [(e["designation"], e["confidence"]) for e in entities]
            if cross_temporal_mode == "global_expansion" and terms:
                visual = " ".join([original] + [name for name, _ in terms])
                terms = [(visual, 1.0)]
            elif not terms and original:
                terms = [(original, 1.0)]
            # Explicit OCR/ASR fields remain independent evidence, with weight 1.
            ocr_terms = ([(str(text).strip(), 1.0)] if text and str(text).strip() else []) + terms
            asr_terms = ([(str(asr_text).strip(), 1.0)] if asr_text and str(asr_text).strip() else []) + terms
            top_visual, _ = self._retrieve_temporal_with_scores(
                visual, query2, query3, k_cand_visual, model_name,
                bool(augment) and not bool(entities), video_id, language,
            ) if visual else ([], {})
            top_ocr, ocr_evidence = self._lexical_rank(ocr_terms, "ocr", k_cand_lexical, video_id)
            top_asr, asr_evidence = self._lexical_rank(asr_terms, "asr", k_cand_lexical, video_id)
            for idx in set(ocr_evidence) | set(asr_evidence):
                evidence[idx] = {**ocr_evidence.get(idx, {}), **asr_evidence.get(idx, {})}
            candidates = list(dict.fromkeys(top_visual + top_ocr + top_asr))
            # Filter-only requests enumerate feasible frames but do not invent a rank source.
            if not original and not ocr_terms and not asr_terms:
                if traffic_filter:
                    candidates = store.structured_filter_search(
                        {f: (v, None) for f, v in traffic_filter.items()}, video_id=video_id, k=k_cand_visual)
                elif objects or detection:
                    candidates = self.mongo_repo.filter_metadata_indices(
                        objects=objects, detection=detection, operator=operator, video_id=video_id, k=k_cand_visual)
            allowed = self._filter_candidates(candidates, objects, detection, operator, traffic_filter, video_id)
            top_visual = list(dict.fromkeys(i for i in top_visual if i in allowed))
            top_ocr = [i for i in top_ocr if i in allowed]
            top_asr = [i for i in top_asr if i in allowed]
            scores = _conditional_rrf(top_visual, top_ocr, top_asr, task_mode)
            ranked = sorted(scores, key=lambda idx: -scores[idx]) if scores else [i for i in candidates if i in allowed]

        if temporal_fuzzy != -1:
            allowed = self._filter_candidates(ranked, objects, detection, operator, traffic_filter, video_id)
            ranked = [i for i in ranked if i in allowed]
        ranked = list(dict.fromkeys(i for i in ranked if i not in exclude_set))
        if not ranked:
            return []
        # Fetch a pool, merge missing/partial payloads, then preserve the fused order.
        # Fetch in pool of top items first to avoid heavy multi-ID scroll on entire candidate set.
        pool_size = max(k_fetch * 3, 100)
        needed_pool = ranked[:pool_size]
        payloads = {d["idx"]: dict(d) for d in store.get_payload_by_indices(needed_pool) if d.get("idx") is not None}
        missing = [i for i in needed_pool if i not in payloads]
        if missing:
            payloads.update({d["idx"]: dict(d) for d in self.mongo_repo.get_by_indices(missing) if d.get("idx") is not None})
        if len(payloads) < k and len(ranked) > pool_size:
            extra = [i for i in ranked[pool_size:] if i not in payloads]
            extra_payloads = {d["idx"]: dict(d) for d in store.get_payload_by_indices(extra) if d.get("idx") is not None}
            payloads.update(extra_payloads)
            extra_missing = [i for i in extra if i not in payloads]
            if extra_missing:
                payloads.update({d["idx"]: dict(d) for d in self.mongo_repo.get_by_indices(extra_missing) if d.get("idx") is not None})
        maximum = max(scores.values(), default=1.0) or 1.0
        results = []
        for idx in ranked:
            if idx not in payloads:
                continue
            doc = payloads[idx]
            doc.update(evidence.get(idx, {}))
            doc["score"] = round(scores[idx] / maximum, 6) if idx in scores else 1.0 / (1 + len(results))
            if idx in scores:
                doc["fusion_score"] = scores[idx]
            results.append(doc)
            if len(results) == k:
                break
        return results

    def _search_province(self, query, query2, query3, text, asr_text, k, model, language,
                         video_id, objects, detection, operator, traffic_filter, excluded,
                         custom, skip_llm, provider, llm_model, api_key, base_url, task_mode):
        query = query.strip()
        if custom is not None:
            try:
                plan = _validate_resolution(custom, query)
                plan['resolver_source'] = 'imported_json'
            except (ValueError, TypeError):
                plan = dict(visual_context=query, historical_entities=[], resolver_source='invalid_json')
        else:
            plan = resolve_province_query(query, use_llm=not skip_llm, provider=provider or 'gemini',
                                          model=llm_model, api_key=api_key, base_url=base_url)
        self.last_resolution = plan
        variants = visual_variants(query, plan)
        plan['visual_queries'] = variants
        pool = max(400, k * 5)
        lists = []
        for variant in variants:
            ids, similarities = self._retrieve_temporal_with_scores(variant, query2, query3, pool,
                                                                   model, False, video_id, language)
            lists.append([(idx, similarities.get(idx, 0)) for idx in ids])
        weights = [1.0 if variant == plan['visual_context'] else .8 if variant == query else .85 for variant in variants]
        visual, _ = fuse_visual_variants(lists, weights)
        visual = visual[:max(800, k * 8)]
        terms = [(e['designation'], e['confidence']) for e in plan['historical_entities']]
        # Preserve the original region as another valid constituent, not just old names.
        terms += [(e['source_entity'], .8) for e in plan['historical_entities'] if e.get('source_entity')]
        terms = list(dict.fromkeys(terms))
        # Bound expensive corpus-wide discovery; every name is still checked on
        # candidate scenes, and separately rewritten visual queries cover all constituents.
        discovery = sorted([(e['designation'], e['confidence']) for e in plan['historical_entities']],
                           key=lambda pair: -pair[1])[:2]
        ocr_terms = discovery + ([(text.strip(), 1.0)] if text and text.strip() else [])
        asr_terms = discovery + ([(asr_text.strip(), 1.0)] if asr_text and asr_text.strip() else [])
        # Discover lexical-only scenes too, while targeted lookup below prevents early
        # occurrences of a common province from consuming the entire evidence budget.
        ocr, oe = self._lexical_rank(ocr_terms, 'ocr', max(100, k * 3), video_id)
        asr, ae = self._lexical_rank(asr_terms, 'asr', max(100, k * 3), video_id)
        ids = list(dict.fromkeys(visual + ocr + asr))
        if not ids and not query and (traffic_filter or objects or detection):
            return self.search(text=text, asr_text=asr_text, k=k, video_id=video_id, objects=objects,
                               detection=detection, operator=operator, traffic_filter=traffic_filter,
                               exclude_indices=excluded, cross_temporal_mode='original')
        allowed = self._filter_candidates(ids, objects, detection, operator, traffic_filter, video_id)
        allowed.difference_update(excluded or ())
        ids = [idx for idx in ids if idx in allowed]
        store = self.vector_service.qdrant_store
        payloads = {d['idx']: dict(d) for d in store.get_payload_by_indices(ids) if d.get('idx') is not None}
        missing = [idx for idx in ids if idx not in payloads]
        payloads.update({d['idx']: dict(d) for d in self.mongo_repo.get_by_indices(missing) if d.get('idx') is not None})
        evidence = {idx: {**oe.get(idx, {}), **ae.get(idx, {})} for idx in set(oe) | set(ae)}
        targeted = self.mongo_repo.candidate_name_evidence(list(payloads.values()), terms)
        for idx, doc in targeted.items():
            dest = evidence.setdefault(idx, {})
            for modality in ('ocr', 'asr'):
                key = f'{modality}_evidence'
                if doc.get(key, {}).get('weighted_score', 0) > dest.get(key, {}).get('weighted_score', 0):
                    dest[key] = doc[key]
                    dest[f'{modality}_text'] = doc.get(f'{modality}_text', '')
                    if modality == 'asr' and 'asr_span' in doc:
                        dest['asr_span'] = doc['asr_span']
        visual = [idx for idx in visual if idx in allowed]
        visual_rank = {idx: rank for rank, idx in enumerate(visual)}
        for doc in evidence.values():
            for modality in ('ocr', 'asr'):
                key = f'{modality}_evidence'
                match = doc.get(key)
                if match and comparison_only_mention(doc.get(f'{modality}_text', ''), match['designation']):
                    del doc[key]
        def lexical_order(modality):
            key = f'{modality}_evidence'
            return sorted((idx for idx in ids if key in evidence.get(idx, {})),
                          key=lambda idx: (-evidence[idx][key]['weighted_score'], visual_rank.get(idx, 100000)))
        scores = _conditional_rrf(visual, lexical_order('ocr'), lexical_order('asr'), task_mode)
        maximum = max(scores.values(), default=1) or 1
        results, selected_times = [], {}
        for idx in sorted(scores, key=lambda idx: -scores[idx]):
            if idx not in payloads:
                continue
            doc = payloads[idx]
            vid = str(doc.get('video_id') or doc.get('L') or '')
            timestamp = doc.get('frame_stamp')
            if timestamp is None and doc.get('fps') and doc.get('frame_id') is not None:
                timestamp = doc['frame_id'] / doc['fps']
            # Avoid spending Top 20 on nearly identical frames; never suppress other videos.
            if timestamp is not None and vid:
                if any(abs(timestamp - prior) < MIN_FRAME_GAP_SECONDS for prior in selected_times.get(vid, [])):
                    continue
                selected_times.setdefault(vid, []).append(timestamp)
            doc.update(evidence.get(idx, {}))
            doc.update(score=round(scores[idx] / maximum, 6), fusion_score=scores[idx])
            results.append(doc)
            if len(results) >= k:
                break
        return results

    def _lexical_rank(self, terms, modality, k, video_id):
        """Eq. (6): max_k confidence_k * Fuzzy(name_k, frame); no name concatenation."""
        best, evidence, unique = {}, {}, {}
        match_counts = {}
        for name, confidence in terms:
            unique[name] = max(unique.get(name, 0), confidence)
        for name, confidence in unique.items():
            if modality == "ocr":
                docs = self.mongo_repo.search_ocr(query=name, limit=k, video_id=video_id)
            else:
                docs = self.mongo_repo.search_asr(
                    query=name, limit=k, video_id=video_id,
                    keyframe_provider=getattr(self.vector_service.qdrant_store, "keyframes_for_asr_span", None),
                )
            for doc in docs:
                idx = doc.get("idx")
                if idx is None:
                    continue
                score = confidence * float(doc.get("lexical_score", 0))
                match_counts[idx] = match_counts.get(idx, 0) + 1
                if score > best.get(idx, 0):
                    best[idx] = score
                    evidence[idx] = {f"{modality}_evidence": {
                        "designation": name, "confidence": confidence,
                        "match_score": doc.get("lexical_score"), "weighted_score": score,
                    }}
                    for field in (("ocr_text",) if modality == "ocr" else ("asr_text", "asr_span")):
                        if field in doc:
                            evidence[idx][field] = doc[field]
        return sorted(best, key=lambda idx: (-best[idx], -match_counts.get(idx, 1)))[:k], evidence

    def _filter_candidates(self, candidates, objects, detection, operator, traffic_filter, video_id):
        allowed = set(candidates)
        if allowed and (objects or detection):
            allowed.intersection_update(self.mongo_repo.filter_metadata_indices(
                list(allowed), objects=objects, detection=detection, operator=operator,
                video_id=video_id, k=len(allowed)))
        if allowed and traffic_filter:
            allowed.intersection_update(self.vector_service.qdrant_store.structured_filter_search(
                {f: (v, None) for f, v in traffic_filter.items()}, video_id=video_id,
                k=len(allowed), candidate_indices=list(allowed)))
        return allowed

    def _retrieve_indices(self, query: str, k: int, model_name: str, augment: bool, video_id: Optional[str], language: str) -> list[int]:
        """Truy xuất danh sách các chỉ số idx keyframe dựa trên vector tương đồng."""
        res = self.vector_service.search(query=query, k=k, model_name=model_name, video_id=video_id, augment=augment, language=language)
        return [idx for idx, sc in res]

    def _retrieve_temporal_with_scores(
        self,
        query1: str,
        query2: Optional[str],
        query3: Optional[str],
        k: int,
        model_name: str,
        augment: bool,
        video_id: Optional[str],
        language: str,
    ) -> tuple[list[int], dict[int, float]]:
        """Truy xuất và tái sắp xếp theo cửa sổ thời gian trượt kèm theo từ điển điểm số."""
        res1 = self.vector_service.search(query=query1, k=k, model_name=model_name, video_id=video_id, augment=augment, language=language)
        if not res1:
            return [], {}

        score_dict = {idx: sc for idx, sc in res1}
        topk_ids1 = [idx for idx, sc in res1]
        topk_sims1 = [sc for idx, sc in res1]

        if query2 is None:
            return topk_ids1, score_dict

        res2 = self.vector_service.search(query=query2, k=k, model_name=model_name, video_id=video_id, augment=augment, language=language)
        topk_ids2 = [idx for idx, sc in res2]
        topk_sims2 = [sc for idx, sc in res2]

        topk_ids3, topk_sims3 = [], []
        if query3 is not None:
            res3 = self.vector_service.search(query=query3, k=k, model_name=model_name, video_id=video_id, augment=augment, language=language)
            topk_ids3 = [idx for idx, sc in res3]
            topk_sims3 = [sc for idx, sc in res3]

        map2 = {idx: r for r, idx in enumerate(topk_ids2)}
        map3 = {idx: r for r, idx in enumerate(topk_ids3)}
        set_ids2 = set(topk_ids2)
        set_ids3 = set(topk_ids3)

        reranking = []
        for i, idx1 in enumerate(topk_ids1):
            max_sim = 0.0
            for offset in range(TEMPORAL_OFFSET_WINDOW):
                temp_sim1 = topk_sims1[i]
                if idx1 + offset in set_ids2:
                    temp_sim1 += topk_sims2[map2[idx1 + offset]]
                    temp_sim2 = 0.0
                    if query3 is not None:
                        for offset2 in range(TEMPORAL_OFFSET_WINDOW):
                            if idx1 + offset + offset2 in set_ids3:
                                temp_sim2 = max(temp_sim2, topk_sims3[map3[idx1 + offset + offset2]])
                    temp_sim1 += temp_sim2
                max_sim = max(max_sim, temp_sim1)
            reranking.append(max_sim)

        zipped = sorted(zip(topk_ids1, reranking), key=lambda x: x[1], reverse=True)
        return [idx for idx, sc in zipped], score_dict


def _rrf_ranking_temporal(topk1: list[int], topk2: list[int], topk3: list[int], wd: int = 10) -> list[int]:
    """Tính điểm xếp hạng tổng hợp Reciprocal Rank Fusion kết hợp cửa sổ thời gian trượt."""
    if not topk1:
        return []

    map2 = {idx: r for r, idx in enumerate(topk2)}
    map3 = {idx: r for r, idx in enumerate(topk3)}
    set_idx2 = set(topk2)
    set_idx3 = set(topk3)

    reranking = []
    for i, idx1 in enumerate(topk1):
        score = 1.0 / (100.0 + i)
        for offset1 in range(wd):
            if idx1 + offset1 in set_idx2:
                score += 1.0 / (100.0 + map2[idx1 + offset1])
                for offset2 in range(wd):
                    if idx1 + offset1 + offset2 in set_idx3:
                        score += 1.0 / (100.0 + map3[idx1 + offset1 + offset2])
        reranking.append(score)

    zipped = sorted(zip(topk1, reranking), key=lambda x: x[1], reverse=True)
    return [idx for idx, sc in zipped]


def _conditional_rrf(visual, ocr, asr, task_mode="kis", kappa=60.0,
                     beta_ocr=1.2, beta_asr=1.2, gamma=0.45):
    """Eq. (8), one-based ranks. Weights are fixed tunable defaults, not fitted metrics."""
    ranks = [{idx: rank for rank, idx in enumerate(dict.fromkeys(ids), 1)}
             for ids in (visual, ocr, asr)]
    wv, wo, wa = (1.0, 1.4, 1.3) if task_mode == "qa" else (1.2, 1.0, 0.8)
    scores = {}
    for idx in dict.fromkeys(visual + ocr + asr):
        so = wo / (kappa + ranks[1][idx]) if idx in ranks[1] else 0
        sa = wa / (kappa + ranks[2][idx]) if idx in ranks[2] else 0
        scores[idx] = (wv / (kappa + ranks[0][idx]) + beta_ocr * so + beta_asr * sa
                       if idx in ranks[0] else gamma * (so + sa))
    return scores
