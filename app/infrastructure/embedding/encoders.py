import os
from dotenv import load_dotenv
load_dotenv()

# Dinh tuyen cache cua HuggingFace va PyTorch truoc khi import transformers
if os.getenv("HF_HOME"):
    os.environ["HF_HOME"] = os.getenv("HF_HOME")
if os.getenv("TRANSFORMERS_CACHE"):
    os.environ["TRANSFORMERS_CACHE"] = os.getenv("TRANSFORMERS_CACHE")
if os.getenv("TORCH_HOME"):
    os.environ["TORCH_HOME"] = os.getenv("TORCH_HOME")
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import logging
from typing import Optional
import numpy as np
import torch

logger = logging.getLogger(__name__)

from app.domain.ports.embedding_port import EmbeddingPort, QueryEncodingPort

# Khởi tạo dịch tự động Google Translator (fallback an toàn, offline-friendly)
_translator = None
_translation_cache: dict[str, str] = {}


def _has_vietnamese_diacritics(text: str) -> bool:
    """Kiểm tra chuỗi có chứa ký tự tiếng Việt hay không."""
    vn_chars = "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ"
    low = text.lower()
    return any(c in low for c in vn_chars)


def translate_vi_to_en(query: str) -> str:
    """Dịch câu truy vấn Tiếng Việt sang Tiếng Anh với bộ nhớ đệm (dùng deep_translator nếu có, fail-safe giữ nguyên)."""
    global _translator
    if not query or not str(query).strip():
        return ""

    clean_text = str(query).strip()
    if not _has_vietnamese_diacritics(clean_text):
        return clean_text

    if clean_text in _translation_cache:
        return _translation_cache[clean_text]

    try:
        if _translator is None:
            from deep_translator import GoogleTranslator
            _translator = GoogleTranslator(source='auto', target='en')
        translated = _translator.translate(clean_text)
        if translated and translated.strip():
            res = translated.strip()
            _translation_cache[clean_text] = res
            return res
    except Exception as e:
        logger.debug("Translation skipped or unavailable: %s", e)

    _translation_cache[clean_text] = clean_text
    return clean_text


def translate_events_batch(events: list[str]) -> list[str]:
    """Dịch toàn bộ chuỗi sự kiện E1..EN với cơ chế fail-fast và fallback tức thì."""
    if not events:
        return []
    return [translate_vi_to_en(ev) for ev in events]


def augment_query(query: str, num: int = 3, **kwargs) -> list[str]:
    """Trả về danh sách câu truy vấn (offline deterministic, không phụ thuộc cloud API bên ngoài)."""
    if not query or not str(query).strip():
        return [query] if query is not None else [""]
    return [str(query).strip()]


# ─────────────────────────────────────────────────────────────────────────────
# 1. JINA EMBEDDINGS ENCODER (1024d)
# Checkpoint: jinaai/jina-embeddings-v5-omni-small (hoặc v3 fallback)
# Hỗ trợ đa ngôn ngữ trực tiếp (kể cả Tiếng Việt)
# ─────────────────────────────────────────────────────────────────────────────
class JinaEncoder(EmbeddingPort):
    """Mô hình mã hóa văn bản Jina Embeddings v5/v3 (1024d) chuẩn xác."""

    def __init__(self, model_name: str = "jinaai/jina-embeddings-v5-omni-small", device: Optional[str] = None):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model_name = model_name
        self.model = None
        self.tokenizer = None
        self._load_model()

    def _load_model(self):
        logger.info("[LOAD] Dang nap checkpoint Jina Embeddings (%s) vao RAM...", self.model_name)
        try:
            from transformers import AutoModel
            target_dtype = torch.float16 if torch.cuda.is_available() else torch.float32

            # 1. Thu nap offline voi local_files_only=True de tranh bi treo do HuggingFace network rate limit
            try:
                self.model = AutoModel.from_pretrained(
                    self.model_name,
                    trust_remote_code=True,
                    local_files_only=True,
                    dtype=target_dtype,
                    low_cpu_mem_usage=False,
                )
                logger.info("[OK] Jina model '%s' da nap offline thanh cong tu local cache!", self.model_name)
            except Exception as offline_err:
                logger.warning("[FALLBACK] Khong the nap Jina offline (%s), dang thu ket noi online...", offline_err)
                self.model = AutoModel.from_pretrained(
                    self.model_name,
                    trust_remote_code=True,
                    local_files_only=False,
                    dtype=target_dtype,
                    low_cpu_mem_usage=False,
                )
                logger.info("[OK] Jina model '%s' da tai va nap thanh cong!", self.model_name)

            if self.device != "cpu":
                self.model = self.model.to(self.device)
            self.model.eval()
            logger.info("[READY] Jina model '%s' (1024d) da san sang tren RAM!", self.model_name)
        except Exception as e:
            logger.error("[ERROR] Loi khi nap Jina Encoder: %s", e)
            raise RuntimeError(f"Khong the khoi tao JinaEncoder: {e}") from e

    def encode_text(self, queries: list[str]) -> np.ndarray:
        """Mã hóa danh sách câu truy vấn thành vector đặc trưng 1024 chiều chuẩn hóa L2."""
        if not queries:
            return np.zeros((0, 1024), dtype=np.float32)

        if self.model is None:
            raise RuntimeError("JinaEncoder chưa được nạp mô hình!")

        with torch.no_grad():
            try:
                emb = self.model.encode(queries, task="retrieval", prompt_name="query")
                if isinstance(emb, torch.Tensor):
                    vec_arr = emb.float().cpu().detach().numpy().astype(np.float32)
                else:
                    vec_arr = np.asarray(emb, dtype=np.float32)
            except Exception:
                emb = self.model.encode(queries, task="retrieval")
                if isinstance(emb, torch.Tensor):
                    vec_arr = emb.float().cpu().detach().numpy().astype(np.float32)
                else:
                    vec_arr = np.asarray(emb, dtype=np.float32)

        # Chuẩn hóa L2
        norms = np.linalg.norm(vec_arr, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return vec_arr / norms


# ─────────────────────────────────────────────────────────────────────────────
# 2. OPENCLIP PE-CORE ENCODER (1280d)
# Checkpoint: hf-hub:timm/PE-Core-bigG-14-448
# Cần dịch câu Tiếng Việt sang Tiếng Anh
# ─────────────────────────────────────────────────────────────────────────────
class ClipEncoder(EmbeddingPort):
    """Mô hình mã hóa văn bản OpenCLIP PE-Core-bigG-14-448 (1280d) chuẩn xác."""

    def __init__(self, model_name: str = "hf-hub:timm/PE-Core-bigG-14-448", device: Optional[str] = None):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model_name = model_name
        self.model = None
        self.tokenizer = None
        self._load_model()

    def _load_model(self):
        logger.info("⏳ Đang nạp checkpoint OpenCLIP PE-Core (%s) vào RAM...", self.model_name)
        try:
            import open_clip
            self.model, _, _ = open_clip.create_model_and_transforms(self.model_name, device=self.device)
            self.model.eval()
            self.tokenizer = open_clip.get_tokenizer(self.model_name)
            logger.info("✅ OpenCLIP '%s' (1280d) đã nạp thành công vào RAM!", self.model_name)
        except Exception as e:
            logger.error("❌ Lỗi khi nạp OpenCLIP Encoder: %s", e)
            raise RuntimeError(f"Không thể khởi tạo ClipEncoder: {e}") from e

    def encode_text(self, queries: list[str]) -> np.ndarray:
        """Dịch sang Tiếng Anh và mã hóa thành vector đặc trưng 1280 chiều chuẩn hóa L2."""
        if not queries:
            return np.zeros((0, 1280), dtype=np.float32)

        if self.model is None or self.tokenizer is None:
            raise RuntimeError("ClipEncoder chưa được nạp mô hình!")

        # Dịch câu truy vấn sang Tiếng Anh
        en_queries = [translate_vi_to_en(q) for q in queries]

        with torch.no_grad():
            toks = self.tokenizer(en_queries).to(self.device)
            emb = self.model.encode_text(toks)
            vec_arr = emb.float().cpu().detach().numpy().astype(np.float32)
            norms = np.linalg.norm(vec_arr, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            return vec_arr / norms


# ─────────────────────────────────────────────────────────────────────────────
# 3. BEiT-3 MULTIMODAL RETRIEVAL ENCODER (1024d)
# Checkpoint: weights/beit3_large_itc_patch16_224.pth
# Tokenizer: beit3.spm qua XLMRobertaTokenizer
# ─────────────────────────────────────────────────────────────────────────────
class BEiT3Encoder(EmbeddingPort):
    """Mô hình mã hóa văn bản BEiT-3 (1024d) chuẩn xác."""

    def __init__(
        self,
        spm_path: str = "beit3.spm",
        checkpoint_path: str = "weights/beit3_large_itc_patch16_224.pth",
        device: Optional[str] = None
    ):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.spm_path = spm_path
        self.checkpoint_path = checkpoint_path
        self.model = None
        self.tokenizer = None
        self._load_model()

    def _load_model(self):
        logger.info("⏳ Đang nạp checkpoint BEiT-3 (%s) vào RAM...", self.checkpoint_path)
        try:
            from transformers import XLMRobertaTokenizer
            if os.path.exists(self.spm_path):
                self.tokenizer = XLMRobertaTokenizer(vocab_file=self.spm_path)
            else:
                self.tokenizer = XLMRobertaTokenizer.from_pretrained("xlm-roberta-base")

            from torchscale.model.BEiT3 import BEiT3
            from torchscale.architecture.config import EncoderConfig

            config = EncoderConfig(
                vocab_size=64010,
                encoder_embed_dim=1024,
                encoder_attention_heads=16,
                encoder_ffn_embed_dim=4096,
                encoder_layers=24,
                multiway=True,
                subln=True,
                drop_path_rate=0.2,
                encoder_normalize_before=True,
                layernorm_embedding=False,
                normalize_output=True,
            )
            self.model = BEiT3(config)

            candidate_paths = [
                self.checkpoint_path,
                os.path.join("d:/DNH/aic2026-mvp", self.checkpoint_path),
                os.path.basename(self.checkpoint_path),
            ]
            loaded = False
            for cp in candidate_paths:
                if os.path.exists(cp):
                    chk = torch.load(cp, map_location="cpu")
                    state_dict = chk["model"] if "model" in chk else chk
                    self.model.load_state_dict(state_dict, strict=False)
                    loaded = True
                    logger.info("✅ Đã nạp trọng số BEiT-3 từ file: %s", cp)
                    break

            if not loaded:
                logger.warning("⚠️ Không tìm thấy file checkpoint BEiT-3 tại %s.", self.checkpoint_path)

            self.model.to(self.device)
            self.model.eval()
            logger.info("✅ BEiT-3 model (1024d) đã nạp thành công vào RAM!")
        except Exception as e:
            logger.error("❌ Lỗi khi nạp BEiT-3 Encoder: %s", e)
            raise RuntimeError(f"Không thể khởi tạo BEiT3Encoder: {e}") from e

    def encode_text(self, queries: list[str]) -> np.ndarray:
        """Dịch sang Tiếng Anh và mã hóa thành vector đặc trưng 1024 chiều chuẩn hóa L2."""
        if not queries:
            return np.zeros((0, 1024), dtype=np.float32)

        if self.model is None or self.tokenizer is None:
            raise RuntimeError("BEiT3Encoder chưa được nạp mô hình!")

        en_queries = [translate_vi_to_en(q) for q in queries]

        with torch.no_grad():
            tokens = self.tokenizer(en_queries, padding=True, truncation=True, max_length=64, return_tensors="pt")
            input_ids = tokens["input_ids"].to(self.device)
            padding_mask = (tokens["attention_mask"] == 0).to(self.device)

            outputs = self.model(
                textual_tokens=input_ids,
                visual_tokens=None,
                text_padding_position=padding_mask
            )
            # Trích xuất CLS token embedding ở vị trí index 0
            cls_emb = outputs["encoder_out"][:, 0, :]
            vec_arr = cls_emb.float().cpu().detach().numpy().astype(np.float32)
            norms = np.linalg.norm(vec_arr, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            return vec_arr / norms


Beit3Encoder = BEiT3Encoder

_encoder_cache = {}


def get_encoder(model_name: Optional[str] = None):
    """Lấy hoặc khởi tạo duy nhất 1 encoder theo mô hình active."""
    m = (model_name or os.getenv("ACTIVE_MODEL", "jina") or "jina").strip().lower()
    if m not in _encoder_cache:
        if m == "clip":
            _encoder_cache[m] = ClipEncoder()
        elif m in ("beit3", "beit-3"):
            _encoder_cache[m] = BEiT3Encoder()
        else:
            _encoder_cache[m] = JinaEncoder()
    return _encoder_cache[m]


class EncoderToolkit(QueryEncodingPort):
    """Adapter exposing the module-level encoder helpers through QueryEncodingPort.

    Every method resolves the module-level function at call time, so behaviour (singleton
    cache, translation cache, patching in tests) is exactly that of the plain functions.
    """

    def get_encoder(self, model_name: Optional[str] = None) -> EmbeddingPort:
        return get_encoder(model_name)

    def augment_query(self, query: str, num: int = 3, **kwargs) -> list[str]:
        return augment_query(query, num=num, **kwargs)

    def translate_vi_to_en(self, query: str) -> str:
        return translate_vi_to_en(query)

    def translate_events_batch(self, events: list[str]) -> list[str]:
        return translate_events_batch(events)
