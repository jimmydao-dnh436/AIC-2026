# app/domain/ports/metadata_repository_port.py
"""
Port (Abstract Interface) - Metadata Repository.

Defines the contract the application layer uses to read and write keyframe metadata
(OCR text, ASR transcripts, objects, detections). The infrastructure layer (MongoDB)
implements it, so services never import or touch a database driver.
"""
from abc import ABC, abstractmethod
from typing import Optional, Any


class MetadataRepositoryPort(ABC):
    """Port defining the metadata store contract (keyframe documents, OCR and ASR search)."""

    @abstractmethod
    def get_by_indices(self, idx_list: list[int]) -> list[dict[str, Any]]:
        """Return keyframe metadata documents for the given idx values, preserving the input order.

        Unknown idx values are skipped; an empty input or a storage failure yields an empty list.
        """
        ...

    @abstractmethod
    def search_ocr(  # noqa: PLR0913, PLR0917 - signature mirrors the adapter
        self, query: str, limit: int = 100, max_edits: Optional[int] = 1,
        prefix_length: int = 1, video_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Lexical (typo-tolerant) search over OCR text; returns matching keyframe documents."""
        ...

    @abstractmethod
    def search_asr(  # noqa: PLR0913, PLR0917 - signature mirrors the adapter
        self, query: str, limit: int = 100, max_edits: Optional[int] = 1,
        prefix_length: int = 1, video_id: Optional[str] = None,
        keyframe_provider=None,
    ) -> list[dict[str, Any]]:
        """Lexical search over ASR transcripts, mapping each match to the keyframes in its span.

        keyframe_provider is an optional callable (span, limit) -> list[dict] that supplies
        keyframes for videos that have no OCR records.
        """
        ...

    @abstractmethod
    def asr_segments_for_video_ranges(
        self,
        video_ranges: dict[str, list[float]],
        context_seconds: float,
        limit: int,
    ) -> Optional[list[dict[str, Any]]]:
        """Return ASR segments overlapping [min - context_seconds, max + context_seconds] per video.

        Args:
            video_ranges: {video_id: [min_stamp_seconds, max_stamp_seconds]} of the evidence frames.
            context_seconds: padding applied on both sides of each video's range.
            limit: maximum number of segments returned.

        Each segment carries _id, video_id, t_start, t_end, frame_start, frame_end and text.
        Returns None when no ASR collection is available (callers then skip ASR enrichment).
        """
        ...

    @abstractmethod
    def list_video_ids(self) -> list[str]:
        """Return the sorted distinct video ids known to the metadata store."""
        ...

    @abstractmethod
    def fuzzy_search(  # noqa: PLR0913, PLR0917 - signature mirrors the adapter
        self,
        detection: Optional[list[str]] = None,
        objects: Optional[list[str]] = None,
        operator: str = "AND",
        text: Optional[str] = None,
        asr_text: Optional[str] = None,
        video_id: Optional[str] = None,
        k: int = 100,
    ) -> list[int]:
        """Fuzzy / text search over OCR, ASR, objects and detections; returns matching idx list."""
        ...

    @abstractmethod
    def filter_metadata_indices(  # noqa: PLR0913 - signature mirrors the adapter
        self, indices=None, *, objects=None, detection=None,
        operator="AND", video_id=None, k=100,
    ):
        """Apply structured constraints (objects, detections, video) as a hard filter.

        When indices is given, only those idx values are considered. Evaluated independently
        of any ranked OCR/ASR list.
        """
        ...

    @abstractmethod
    def upsert_frame(self, doc: dict[str, Any]) -> bool:
        """Insert or update one keyframe metadata document keyed by doc["idx"]; True on success."""
        ...

    @abstractmethod
    def candidate_name_evidence(self, frames, terms, nearby_seconds=12.0):
        """Check retrieved frames directly for candidate-name evidence in OCR/ASR text.

        Returns {idx: {"ocr_evidence": ..., "asr_evidence": ...}}; ASR outside the frame's own span
        is marked nearby (within nearby_seconds) and discounted. Empty frames or terms yield {}.
        """
        ...
