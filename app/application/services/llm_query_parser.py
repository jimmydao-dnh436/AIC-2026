import os
import re
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def parse_query_with_llm(raw_text: str) -> dict[str, Any]:
    """Sử dụng 100% Gemini LLM (không hardcode từ khóa/quy tắc) để phân tích ngữ nghĩa sâu của câu truy vấn thành các luồng tìm kiếm đa phương thức."""
    if not raw_text or not raw_text.strip():
        return {
            "visual_description_en": "",
            "visual_description_vi": "",
            "ocr_keywords": [],
            "asr_keywords": [],
        }

    clean_text = raw_text.strip()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        logger.warning("GEMINI_API_KEY chưa được cấu hình trong .env!")
        return {
            "visual_description_en": clean_text,
            "visual_description_vi": clean_text,
            "ocr_keywords": [clean_text],
            "asr_keywords": [clean_text],
        }

    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        prompt = f"""Bạn là hệ thống AI phân tích truy vấn video đa phương thức (Multimodal Video Retrieval) cho cuộc thi AI Challenge.
Phân tích yêu cầu hoặc câu hỏi sau của người dùng: "{clean_text}"

Hãy trích xuất và trả về đúng 1 JSON object hợp lệ (không kèm bất kỳ văn bản giải thích nào khác):
{{
  "visual_description_en": "Mô tả hình ảnh trực quan khách quan bằng tiếng Anh cho mô hình Text-to-Image (ví dụ: 'a multi-vehicle traffic accident on the road with damaged cars')",
  "visual_description_vi": "Mô tả hình ảnh trực quan bằng tiếng Việt loại bỏ các từ để hỏi (ví dụ: 'vụ tai nạn giao thông xe ô tô va chạm trên đường')",
  "ocr_keywords": ["danh sách 2-4 từ/cụm từ ngắn gọn tiếng Việt có khả năng xuất hiện dưới dạng chữ tiêu đề trên video"],
  "asr_keywords": ["danh sách 2-4 từ/cụm từ ngắn gọn tiếng Việt có khả năng được nói trong lời thoại video"]
}}"""

        resp = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=prompt,
        )
        raw_resp = resp.text.strip()
        m = re.search(r'\{.*\}', raw_resp, re.DOTALL)
        if m:
            data = json.loads(m.group())
            logger.info("Gemini LLM Query Decomposition: %s", data)
            return data
    except Exception as e:
        logger.error("Lỗi khi gọi Gemini LLM Query Decomposition: %s", e)

    return {
        "visual_description_en": clean_text,
        "visual_description_vi": clean_text,
        "ocr_keywords": [clean_text],
        "asr_keywords": [clean_text],
    }
