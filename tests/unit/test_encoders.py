"""Unit test cho encoders, translation, query augmentation và RRF ranking logic."""
import numpy as np
from unittest.mock import patch, MagicMock
from app.infrastructure.embedding.encoders import (
    translate_vi_to_en, augment_query, get_encoder
)
from app.application.services.hybrid_search_service import _rrf_ranking_temporal


def test_rrf_ranking_temporal_logic() -> None:
    topk1 = [101, 102, 103]
    topk2 = [102, 104, 105]
    topk3 = [102, 103, 106]
    ranked = _rrf_ranking_temporal(topk1, topk2, topk3, wd=5)
    assert len(ranked) >= 3
    assert 102 in ranked[:3]


def test_translate_vi_to_en() -> None:
    # Test empty or english strings
    assert translate_vi_to_en("") == ""
    assert translate_vi_to_en("red car") == "red car"


def test_augment_query_empty() -> None:
    res = augment_query("", num=3)
    assert res == [""]


def test_get_encoder_singleton() -> None:
    with patch("app.infrastructure.embedding.encoders.JinaEncoder") as mock_jina:
        enc1 = get_encoder("jina")
        enc2 = get_encoder("jina")
        assert enc1 is enc2
