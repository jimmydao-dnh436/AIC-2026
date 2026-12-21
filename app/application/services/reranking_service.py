import logging
from typing import Any
from app.domain.enums.task_type import TaskType

logger = logging.getLogger(__name__)


class RerankingService:
    """Tinh chỉnh xếp hạng kết quả tìm kiếm theo từng bài toán đặc thù (KIS, QA, TRAKE)."""

    def rerank_docs(
        self,
        docs: list[dict[str, Any]],
        task_type: TaskType = TaskType.KIS,
    ) -> list[dict[str, Any]]:
        """Tái sắp xếp danh sách tài liệu kết quả theo mục tiêu của bài toán truy vấn."""
        if not docs:
            return []

        # Hybrid results already encode query-specific evidence (paper Eq. 8).
        # Generic bonuses for any text/object would override that ranking.
        if all("fusion_score" in doc for doc in docs):
            return sorted(docs, key=lambda d: -d["fusion_score"])

        if task_type == TaskType.KIS:
            return self._rerank_kis(docs)
        elif task_type == TaskType.QA:
            return self._rerank_qa(docs)
        elif task_type == TaskType.TRAKE:
            return self._rerank_trake(docs)
        return docs

    def _rerank_kis(self, docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Tối ưu xếp hạng cho bài toán KIS ưu tiên khung hình có thông tin chi tiết."""
        def score_fn(doc: dict[str, Any]) -> float:
            base = doc.get("score", 1.0)
            if doc.get("objects"):
                base += 0.02 * min(len(doc["objects"]), 3)
            if doc.get("text") or doc.get("ocr_text"):
                base += 0.02
            return base

        return sorted(docs, key=score_fn, reverse=True)

    def _rerank_qa(self, docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Tối ưu xếp hạng cho bài toán Q&A ưu tiên khung hình có chứa chữ OCR hoặc lời thoại ASR."""
        def score_fn(doc: dict[str, Any]) -> float:
            base = doc.get("score", 1.0)
            if doc.get("ocr_text") or doc.get("text"):
                base += 0.05
            if doc.get("asr_text"):
                base += 0.05
            return base

        return sorted(docs, key=score_fn, reverse=True)

    def _rerank_trake(self, docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Tối ưu xếp hạng cho bài toán TRAKE gom cụm các khung hình gần nhau trong cùng video."""
        if not docs:
            return docs

        clusters: list[list[dict[str, Any]]] = []
        for d in docs:
            v_id = d.get("video_id") or d.get("L")
            f_stamp = d.get("frame_stamp") or 0.0
            placed = False
            for cluster in clusters:
                last_d = cluster[-1]
                last_vid = last_d.get("video_id") or last_d.get("L")
                last_stamp = last_d.get("frame_stamp") or 0.0
                if last_vid == v_id and abs(last_stamp - f_stamp) <= 5.0:
                    cluster.append(d)
                    placed = True
                    break
            if not placed:
                clusters.append([d])

        scored_clusters = [(sum(item.get("score", 1.0) for item in c), c) for c in clusters]
        scored_clusters.sort(key=lambda x: x[0], reverse=True)

        ranked = []
        for _, cluster in scored_clusters:
            ranked.extend(cluster)
        return ranked
