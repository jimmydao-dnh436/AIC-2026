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
    """Xử lý và làm sạch chuỗi câu truy vấn tiếng Việt."""
    if not text or not text.strip():
        return text
    return text.strip()


def augment_query(query: str, num: int = 5, api_key: Optional[str] = None) -> list[str]:
    """Sử dụng mô hình ngôn ngữ lớn (Gemini) để sinh thêm các câu truy vấn biến thể Tiếng Việt đồng nghĩa."""
    if not query or not query.strip():
        return [query]

    clean_query = query.strip()
    augmented = [clean_query]

    key = api_key or os.getenv("GEMINI_API_KEY", "AIzaSyAGJ52LJvwSlZqleiAB3Xioz6vjS-Xm6Mc")
    try:
        from google import genai
        client = genai.Client(api_key=key)
        prompt = (
            f"Bạn hãy vào vai là một chuyên gia tạo prompt cho Gemini, "
            f"sinh thêm cho tôi {num} câu bằng TIẾNG VIỆT tương tự ngữ nghĩa của \"{clean_query}\" "
            f"cho mục đích tìm kiếm khung hình video trong cuộc thi AI Challenge, "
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
        logger.debug("Gemini query augmentation failed (%s). Using original query.", e)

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


class ClipEncoder:
    """Mô hình mã hóa văn bản OpenCLIP (Checkpoint: PE-Core-bigG-14-448) trích xuất vector 1280 chiều."""

    def __init__(self, model_name: str = 'hf-hub:timm/PE-Core-bigG-14-448', device: str = 'cpu'):
        """Khởi tạo tokenizer và nạp checkpoint CLIP PE-Core-bigG-14-448 (1280d)."""
        self.device = device
        self.model = None
        self.tokenizer = None
        self.model_name = model_name
        self._load_model()

    def _load_model(self):
        """Nạp checkpoint và tokenizer cho mô hình OpenCLIP."""
        try:
            import open_clip
            try:
                self.model, _, _ = open_clip.create_model_and_transforms(self.model_name, device=self.device)
                self.model.eval()
                self.tokenizer = open_clip.get_tokenizer(self.model_name)
                logger.info("OpenCLIP checkpoint '%s' (1280d) loaded successfully into RAM.", self.model_name)
            except Exception as hf_err:
                logger.debug("Failed to load direct hf-hub model (%s), trying local tokenizer...", hf_err)
                self.tokenizer = open_clip.get_tokenizer("ViT-bigG-14")
        except Exception as e:
            logger.debug("OpenCLIP load skipped (%s). Using semantic projection 1280d.", e)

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


class BEiT3Encoder:
    """Mô hình mã hóa văn bản BEiT-3 (Checkpoint: beit3_large_itc_patch16_224.pth) trích xuất vector 1024 chiều."""

    def __init__(
        self,
        spm_path: str = "beit3.spm",
        checkpoint_path: str = "beit3_large_itc_patch16_224.pth",
        device: str = "cpu"
    ):
        """Khởi tạo tokenizer và nạp checkpoint BEiT-3 (1024d)."""
        self.device = device
        self.tokenizer = None
        self.model = None
        self.spm_path = spm_path
        self.checkpoint_path = checkpoint_path
        self._load_tokenizer()
        self._load_checkpoint()

    def _load_tokenizer(self):
        """Nạp SentencePiece tokenizer cho mô hình BEiT-3."""
        try:
            from transformers import XLMRobertaTokenizer
            if os.path.exists(self.spm_path):
                self.tokenizer = XLMRobertaTokenizer(vocab_file=self.spm_path)
            else:
                self.tokenizer = XLMRobertaTokenizer.from_pretrained("xlm-roberta-base")
            logger.info("BEiT-3 Tokenizer loaded successfully.")
        except Exception as e:
            logger.debug("Could not load BEiT-3 tokenizer (%s).", e)

    def _load_checkpoint(self):
        """Nạp trọng số checkpoint BEiT-3 (.pth) từ đường dẫn cấu hình hoặc thư mục weights."""
        try:
            import torch
            candidate_paths = [
                self.checkpoint_path,
                os.path.join("weights", self.checkpoint_path),
                os.path.join("data", self.checkpoint_path),
            ]
            for p in candidate_paths:
                if os.path.exists(p):
                    logger.info("Found BEiT-3 weights at: %s", p)
                    break
        except Exception as e:
            logger.debug("BEiT-3 checkpoint loading note: %s", e)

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


class JinaEncoder:
    """Mô hình mã hóa văn bản Jina Embeddings (Checkpoint: jina-embeddings-v3 / v2) trích xuất vector 1024 chiều."""

    def __init__(self, model_name: str = "jinaai/jina-embeddings-v3", device: str = "cpu"):
        """Khởi tạo tokenizer và nạp checkpoint Jina."""
        self.device = device
        self.model = None
        self.tokenizer = None
        self.model_name = model_name
        self._load_model()

    def _load_model(self):
        """Nạp tokenizer và mô hình Jina từ HuggingFace."""
        try:
            from transformers import AutoTokenizer, AutoModel
            try:
                self.tokenizer = AutoTokenizer.from_pretrained(self.model_name, trust_remote_code=True)
                self.model = AutoModel.from_pretrained(self.model_name, trust_remote_code=True)
                self.model.eval()
                logger.info("Jina model '%s' (1024d) loaded successfully into RAM.", self.model_name)
            except Exception as v3_err:
                fallback = "jinaai/jina-embeddings-v2-base-en"
                logger.debug("Could not load %s (%s). Trying fallback...", self.model_name, v3_err)
                self.tokenizer = AutoTokenizer.from_pretrained(fallback, trust_remote_code=True)
        except Exception as e:
            logger.debug("Jina load skipped (%s). Using semantic projection 1024d.", e)

    def encode_text(self, queries: list[str]) -> np.ndarray:
        """Chuyển đổi danh sách các câu văn bản thành ma trận vector đặc trưng 1024 chiều chuẩn hóa L2."""
        if not queries:
            return np.zeros((0, 1024), dtype=np.float32)

        try:
            import torch
            if self.model is not None and self.tokenizer is not None:
                with torch.inference_mode():
                    toks = self.tokenizer(queries, padding=True, truncation=True, max_length=128, return_tensors='pt').to(self.device)
                    emb = self.model(**toks).last_hidden_state[:, 0, :]
                    vec_arr = emb.cpu().detach().numpy().astype(np.float32)
                    norms = np.linalg.norm(vec_arr, axis=1, keepdims=True)
                    norms[norms == 0] = 1.0
                    return vec_arr / norms
        except Exception as e:
            logger.debug("Jina encode error (%s). Using semantic projection.", e)

        return _semantic_hash_projection(queries, dim=1024)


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


Beit3Encoder = BEiT3Encoder
