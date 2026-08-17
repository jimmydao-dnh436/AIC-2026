import logging
from typing import Optional, Any
from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository

logger = logging.getLogger(__name__)


class ASRSearchService:
    """Dịch vụ tìm kiếm đoạn video dựa trên nội dung lời thoại bóc băng ASR trên MongoDB."""

    def __init__(self, mongo_repo: MongoMetadataRepository):
        """Khởi tạo repository truy vấn metadata MongoDB."""
        self.mongo_repo = mongo_repo

    def search(
        self,
        asr_query: Optional[str] = None,
        video_id: Optional[str] = None,
        k: int = 100,
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        """Thực hiện tìm kiếm lời thoại trên metadata MongoDB."""
        if not asr_query or not asr_query.strip():
            return []

        fuzzy_indices = self.mongo_repo.fuzzy_search(
            asr_text=asr_query.strip(),
            video_id=video_id,
            k=k,
        )

        if not fuzzy_indices:
            return []

        return self.mongo_repo.get_by_indices(fuzzy_indices[:k])

