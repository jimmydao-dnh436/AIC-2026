"""Practical province expansion; administrative membership is not synonymy.

Catalog: Resolution 202/2025/QH15, 12 June 2025.
https://baochinhphu.vn/nghi-quyet-cua-quoc-hoi-ve-sap-xep-don-vi-hanh-chinh-cap-tinh-102250612191145158.htm
"""
import re
from app.domain.lexical_matching import fold_text, phrase_pattern
from app.application.services.cross_temporal_service import HCM, _rule_based_fallback, resolve_cross_temporal_query

# Only former constituents whose names differ from the resulting province.
PROVINCES = {
    "Tuyên Quang": ("Hà Giang",), "Lào Cai": ("Yên Bái",),
    "Thái Nguyên": ("Bắc Kạn",), "Phú Thọ": ("Vĩnh Phúc", "Hòa Bình"),
    "Bắc Ninh": ("Bắc Giang",), "Hưng Yên": ("Thái Bình",),
    "Hải Phòng": ("Hải Dương",), "Ninh Bình": ("Hà Nam", "Nam Định"),
    "Quảng Trị": ("Quảng Bình",), "Đà Nẵng": ("Quảng Nam",),
    "Quảng Ngãi": ("Kon Tum",), "Gia Lai": ("Bình Định",),
    "Khánh Hòa": ("Ninh Thuận",), "Lâm Đồng": ("Đắk Nông", "Bình Thuận"),
    "Đắk Lắk": ("Phú Yên",), "TP.HCM": ("Bình Dương", "Bà Rịa - Vũng Tàu"),
    "Đồng Nai": ("Bình Phước",), "Tây Ninh": ("Long An",),
    "Cần Thơ": ("Hậu Giang", "Sóc Trăng"), "Vĩnh Long": ("Bến Tre", "Trà Vinh"),
    "Đồng Tháp": ("Tiền Giang",), "Cà Mau": ("Bạc Liêu",),
    "An Giang": ("Kiên Giang",),
}


def resolve_province_query(raw_text, **llm_options):
    query = (raw_text or "").strip()
    # Specific context provides ordering hints; it is not required for membership expansion.
    local = _rule_based_fallback(query)
    entities = {fold_text(e['designation']): {**e, 'confidence': .95} for e in local['historical_entities']}
    sources = []
    for current, former in PROVINCES.items():
        aliases = (*HCM, "Hồ Chí Minh", "Ho Chi Minh", "HCM") if current == "TP.HCM" else (current,)
        found = next((m.group() for alias in sorted(aliases, key=len, reverse=True)
                      if (m := re.search(phrase_pattern(alias), query, re.I))), None)
        if not found:
            continue
        if (current == 'TP.HCM' and fold_text(found) == 'ho chi minh'
                and re.search(r'\b(?:bac|chu tich|lanh tu) ho chi minh\b', fold_text(query))):
            continue  # A person's name is not an administrative-region request.
        # An explicitly pre-merger query should not be broadened to 2025 constituents.
        historical = re.search(r'\b(?:19\d{2}|200\d|201\d|202[0-4])\b', query)
        if historical and not re.search(r'hiện nay|sáp nhập|tỉnh mới|thành phố mới', query, re.I):
            continue
        sources.append(found)
        for name in former:
            entities.setdefault(fold_text(name), dict(designation=name, confidence=.75,
                                source_entity=found, relation_type='merged-into'))
        if current == 'TP.HCM':
            entities.setdefault(fold_text('Vũng Tàu'), dict(designation='Vũng Tàu', confidence=.75,
                                source_entity=found, relation_type='part-of'))
    if not entities and not sources:
        result = resolve_cross_temporal_query(query, **llm_options)
        return {**result, 'resolver_source': 'llm_or_local_fallback'}
    context = query
    for name in sources + [e['source_entity'] for e in entities.values()]:
        context = re.sub(phrase_pattern(name), '', context, flags=re.I)
    context = re.sub(r'\bhiện nay\b', '', context, flags=re.I)
    context = re.sub(r'\s+([.,;])', r'\1', ' '.join(context.split())).strip(' ,.;')
    return dict(visual_context=context or query, historical_entities=list(entities.values())[:16],
                resolver_source='province_catalog' if sources else 'local_rules', catalog_version='2025-06-12')


def visual_variants(query, resolution):
    """Keep event words intact; substitute each name separately, never a bag of names."""
    variants = [query, resolution.get('visual_context') or query]
    for e in sorted(resolution.get('historical_entities', []), key=lambda e: -e['confidence']):
        source = e.get('source_entity')
        if not isinstance(source, str) or not source.strip():
            continue
        variant = re.sub(phrase_pattern(source), lambda _: e['designation'], query, flags=re.I)
        variant = re.sub(r'\bhiện nay\b', '', variant, flags=re.I)
        variants.append(' '.join(variant.split()))
    return list(dict.fromkeys(v.strip() for v in variants if v and v.strip()))[:6]


def fuse_visual_variants(lists, weights=None):
    """Best weighted rank: repeating a generic scene across aliases earns no votes."""
    contributions = {}
    weights = weights or [1.0] * len(lists)
    for rows, weight in zip(lists, weights):
        for rank, (idx, _) in enumerate(rows, 1):
            contributions.setdefault(idx, []).append(weight / (60 + rank))
    scores = {idx: max(values) for idx, values in contributions.items()}
    return sorted(scores, key=lambda idx: -scores[idx]), scores


def comparison_only_mention(text, designation):
    """Reject an explicit comparison as proof of scene location, not all mentions.

    ASR example: 'tại tỉnh Kiên Giang ... đứng thứ ba ... sau tỉnh Sóc Trăng'.
    If another occurrence directly places the scene there, keep that evidence.
    """
    matches = list(re.finditer(phrase_pattern(designation), text or '', re.I))
    if not matches:
        return False
    for match in matches:
        prefix = fold_text((text or '')[:match.start()])[-100:]
        # Last clause matters; a new locative phrase overrides an earlier comparison.
        comparison = list(re.finditer(r'\b(?:so voi|so sanh voi|dung sau|sau tinh|sau cac tinh|cao hon|thap hon)\b', prefix))
        if not comparison:
            return False
        tail = prefix[comparison[-1].end():]
        if re.search(r'\b(?:tai|thuoc|o tinh|o thanh pho)\b', tail):
            return False
    return True
