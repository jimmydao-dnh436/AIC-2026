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
        """Thực hiện tìm kiếm lời thoại và ánh xạ sang keyframes trực tiếp."""
        if not asr_query or not asr_query.strip():
            return []

        return self.mongo_repo.search_asr(
            query=asr_query.strip(),
            limit=k,
            video_id=video_id,
        )
