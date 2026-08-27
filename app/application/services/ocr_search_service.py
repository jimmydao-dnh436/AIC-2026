import logging
from typing import Optional, Any
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository

logger = logging.getLogger(__name__)


class OCRSearchService:
    """Dịch vụ tìm kiếm khung hình dựa trên chữ nhận dạng được qua OCR trên MongoDB."""

    def __init__(self, mongo_repo: MongoMetadataRepository):
        """Khởi tạo repository truy vấn metadata MongoDB."""
        self.mongo_repo = mongo_repo

    def search(
        self,
        ocr_query: Optional[str] = None,
        objects: Optional[list[str]] = None,
        detection: Optional[list[str]] = None,
        operator: str = "AND",
        video_id: Optional[str] = None,
        k: int = 100,
    ) -> list[dict[str, Any]]:
        """Tìm kiếm các khung hình có chứa từ khóa OCR tương ứng trên MongoDB."""
        # 1. Nếu chỉ tìm chữ OCR (95% trường hợp) -> Dùng search_ocr (Single Roundtrip)
        if ocr_query and not objects and not detection:
            return self.mongo_repo.search_ocr(
                query=ocr_query,
                limit=k,
                video_id=video_id,
            )

        # 2. Nếu có kèm bộ lọc objects / detection
        matching_indices = self.mongo_repo.fuzzy_search(
            detection=detection,
            objects=objects,
            operator=operator,
            text=ocr_query,
            video_id=video_id,
            k=k,
        )

        if not matching_indices:
            return []

        return self.mongo_repo.get_by_indices(matching_indices)
