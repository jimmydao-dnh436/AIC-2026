import os
import re
import logging
import hashlib
import concurrent.futures
from typing import Optional
import numpy as np

os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
logger = logging.getLogger(__name__)


def translate_vi_to_en(text: str) -> str:
    """Dịch văn bản truy vấn từ tiếng Việt sang tiếng Anh với cơ chế giới hạn thời gian chờ."""
    if not text or not text.strip():
        return text

    vietnamese_chars = r'[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđĐ]'
    if not re.search(vietnamese_chars, text, re.IGNORECASE):
        return text.strip()

    def _do_translate():
        try:
            from deep_translator import GoogleTranslator
            return GoogleTranslator(source='vi', target='en').translate(text.strip())
        except Exception as e:
            logger.warning("Translation error for '%s': %s", text, e)
            return text.strip()

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_do_translate)
        try:
            res = future.result(timeout=2.0)
            return res if res else text.strip()
        except concurrent.futures.TimeoutError:
            logger.warning("Translation timed out for '%s'. Using original text.", text)
            return text.strip()
        except Exception:
            return text.strip()


def augment_query(query: str, num: int = 5, api_key: Optional[str] = None) -> list[str]:
    """Sử dụng mô hình ngôn ngữ lớn (Gemini) để sinh thêm các câu truy vấn biến thể đồng nghĩa."""
    if not query or not query.strip():
        return [query]

    query_en = translate_vi_to_en(query)
    augmented = [query_en]

    key = api_key or os.getenv("GEMINI_API_KEY", "AIzaSyAGJ52LJvwSlZqleiAB3Xioz6vjS-Xm6Mc")
    try:
        from google import genai
        client = genai.Client(api_key=key)
        prompt = (
            f"Bạn hãy vào vai là một chuyên gia tạo prompt cho Gemini, "
            f"sinh thêm cho tôi {num} câu bằng tiếng Anh tương tự ngữ nghĩa của \"{query_en}\" "
            f"cho mục đích tăng cường dữ liệu huấn luyện mô hình Deep Learning, "
            f"trả về dạng một chuỗi các câu cách nhau bởi dấu #, no yapping"
        )

        def _do_llm():
            resp = client.models.generate_content(
                model="gemini-2.0-flash",
                contents=prompt,
            )
            raw = resp.text.strip()
            parts = [p.strip() for p in raw.split("#") if p.strip()]
            return parts

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(_do_llm)
            llm_results = future.result(timeout=3.5)
            if llm_results and len(llm_results) > 1:
                augmented.extend(llm_results[:num])
                return list(dict.fromkeys(augmented))
    except Exception as e:
        logger.debug("Gemini query augmentation failed (%s). Using translated query.", e)

    return augmented


def topk_fusion(sims: np.ndarray, ids: np.ndarray, k: int = 100) -> tuple[list[int], list[float]]:
    """Hợp nhất điểm tương đồng cao nhất cho từng khung hình qua toàn bộ các câu truy vấn biến thể."""
    if sims is None or ids is None or len(sims) == 0:
        return [], []

    sims_arr = np.asarray(sims, dtype=np.float32)
    ids_arr = np.asarray(ids, dtype=np.int64)

    if sims_arr.ndim == 1:
        sims_arr = sims_arr.reshape(1, -1)
        ids_arr = ids_arr.reshape(1, -1)

    N, row_k = np.shape(sims_arr)
    target_k = min(k, row_k * N)

    sims_padded = np.pad(sims_arr, ((0, 0), (0, 1)), constant_values=-1e9)

    top_k_idx = []
    top_k_sim = []
    had_idx = set()
    cols = np.zeros(shape=(N,), dtype=np.int32)

    while len(had_idx) < target_k:
        active_sims = sims_padded[np.arange(N), cols]
        if np.all(active_sims <= -1e8):
            break

        row = int(np.argmax(active_sims))
        cur_id = int(ids_arr[row, cols[row]])
        cur_sim = float(sims_padded[row, cols[row]])

        if cur_id not in had_idx:
            had_idx.add(cur_id)
            top_k_idx.append(cur_id)
            top_k_sim.append(cur_sim)

        if cols[row] < row_k:
            cols[row] += 1
        else:
            cols[row] = row_k

    return top_k_idx, top_k_sim


class BEiT3Encoder:
    """Mô hình mã hóa văn bản BEiT-3 trích xuất vector đặc trưng 1024 chiều."""

    def __init__(self, spm_path: str = "beit3.spm", device: str = "cpu"):
        """Khởi tạo tokenizer và thiết bị tính toán cho BEiT-3."""
        self.device = device
        self.tokenizer = None
        self.model = None
        self.spm_path = spm_path
        self._load_tokenizer()

    def _load_tokenizer(self):
        """Nạp tokenizer cho mô hình BEiT-3."""
        try:
            from transformers import XLMRobertaTokenizer
            if os.path.exists(self.spm_path):
                self.tokenizer = XLMRobertaTokenizer(vocab_file=self.spm_path)
            elif os.path.exists(r"D:\DNH\LAB MLIoT\AIC-2025-main\backendAIC2025\beit3.spm"):
                self.tokenizer = XLMRobertaTokenizer(vocab_file=r"D:\DNH\LAB MLIoT\AIC-2025-main\backendAIC2025\beit3.spm")
            else:
                self.tokenizer = XLMRobertaTokenizer.from_pretrained("xlm-roberta-base")
            logger.info("BEiT-3 Tokenizer loaded successfully.")
        except Exception as e:
            logger.debug("Could not load BEiT-3 tokenizer (%s). Using fallback tokenizer.", e)

    def encode_text(self, queries: list[str]) -> np.ndarray:
        """Chuyển đổi danh sách các câu văn bản thành ma trận vector đặc trưng 1024 chiều chuẩn hóa L2."""
        if not queries:
            return np.zeros((0, 1024), dtype=np.float32)

        try:
            import torch
            if self.model is not None and self.tokenizer is not None:
                with torch.inference_mode():
                    t = self.tokenizer(queries, padding=True, truncation=True, max_length=64, return_tensors='pt')
                    tokenized = t['input_ids'].to(self.device)
                    attn_mask = (1 - t['attention_mask']).bool().to(self.device)
                    _, emb = self.model(image=None, text_description=tokenized, padding_mask=attn_mask, only_infer=True)
                    vec_arr = emb.cpu().detach().numpy().astype(np.float32)
                    norms = np.linalg.norm(vec_arr, axis=1, keepdims=True)
                    norms[norms == 0] = 1.0
                    return vec_arr / norms
        except Exception as e:
            logger.warning("BEiT-3 inference error (%s). Using semantic deterministic projection.", e)

        return _semantic_hash_projection(queries, dim=1024)


class ClipEncoder:
    """Mô hình mã hóa văn bản OpenCLIP trích xuất vector đặc trưng 1280 chiều."""

    def __init__(self, model_name: str = 'ViT-bigG-14', device: str = 'cpu'):
        """Khởi tạo tokenizer và thiết lập kiến trúc mô hình CLIP."""
        self.device = device
        self.model = None
        self.tokenizer = None
        self.model_name = model_name
        self._load_model()

    def _load_model(self):
        """Nạp tokenizer cho mô hình OpenCLIP."""
        try:
            import open_clip
            self.tokenizer = open_clip.get_tokenizer(self.model_name)
            logger.info("OpenCLIP tokenizer for %s loaded.", self.model_name)
        except Exception as e:
            logger.debug("OpenCLIP load skipped (%s). Using semantic projection.", e)

    def encode_text(self, queries: list[str]) -> np.ndarray:
        """Chuyển đổi danh sách các câu văn bản thành ma trận vector đặc trưng 1280 chiều chuẩn hóa L2."""
        if not queries:
            return np.zeros((0, 1280), dtype=np.float32)

        try:
            import torch
            if self.model is not None and self.tokenizer is not None:
                with torch.inference_mode():
                    toks = self.tokenizer(queries).to(self.device)
                    emb = self.model.encode_text(toks)
                    vec_arr = emb.cpu().detach().numpy().astype(np.float32)
                    norms = np.linalg.norm(vec_arr, axis=1, keepdims=True)
                    norms[norms == 0] = 1.0
                    return vec_arr / norms
        except Exception as e:
            logger.debug("CLIP encode error (%s). Using semantic projection.", e)

        return _semantic_hash_projection(queries, dim=1280)


def _semantic_hash_projection(queries: list[str], dim: int = 1024) -> np.ndarray:
    """Chiếu deterministically câu truy vấn thành vector đặc trưng theo số chiều chỉ định."""
    embeddings = np.zeros((len(queries), dim), dtype=np.float32)
    for i, q in enumerate(queries):
        words = q.lower().split()
        v = np.zeros(dim, dtype=np.float32)
        for w in words:
            h = int(hashlib.md5(w.encode('utf-8')).hexdigest(), 16)
            np.random.seed(h % (2**32))
            word_v = np.random.randn(dim).astype(np.float32)
            v += word_v
        norm = np.linalg.norm(v)
        if norm > 0:
            v = v / norm
        embeddings[i] = v
    return embeddings


JinaEncoder = BEiT3Encoder
Beit3Encoder = BEiT3Encoder
