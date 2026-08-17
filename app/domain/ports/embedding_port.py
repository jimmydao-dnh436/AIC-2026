# app/domain/ports/embedding_port.py
"""
Port (Abstract Interface) — Embedding Encoder
Định nghĩa contract để encode text/image thành vector.
Infrastructure sẽ implement bằng CLIP hoặc BEiT3.
"""
from abc import ABC, abstractmethod


class EmbeddingPort(ABC):

    @abstractmethod
    async def encode_text(self, text: str) -> list[float]:
        """Encode câu text thành embedding vector."""
        ...

    @abstractmethod
    async def encode_image(self, image_path: str) -> list[float]:
        """Encode ảnh keyframe thành embedding vector."""
        ...
