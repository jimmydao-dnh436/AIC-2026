"""Vietnamese phrase matching shared by Atlas, local Mongo and offline retrieval."""
import re
import unicodedata
from functools import lru_cache


def fold_text(text: str) -> str:
    text = unicodedata.normalize("NFD", str(text).lower().replace("đ", "d"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return " ".join(re.findall(r"\w+", text))


_LETTERS = {
    "a": "aàáảãạăằắẳẵặâầấẩẫậ", "e": "eèéẻẽẹêềếểễệ",
    "i": "iìíỉĩị", "o": "oòóỏõọôồốổỗộơờớởỡợ",
    "u": "uùúủũụưừứửữự", "y": "yỳýỷỹỵ", "d": "dđ",
}


@lru_cache(maxsize=512)
def phrase_pattern(query: str, max_edits: int = 0) -> str:
    """Match a complete phrase with at most one character edit, never word-wise OR.

    Folding and punctuation normalization do not count as edits. Long queries
    use exact folded matching locally to bound regex complexity.
    """
    folded = fold_text(query)
    if not folded:
        return r"(?!)"
    chars = [r"[\W_]+" if c == " " else
             "[" + _LETTERS[c] + "]" if c in _LETTERS else re.escape(c)
             for c in folded]
    variants = ["".join(chars)]
    if max_edits and 3 <= len(folded) <= 80:
        for i, c in enumerate(folded):
            variants.append("".join(chars[:i] + [r"(?:\w|[\W_]+)?"] + chars[i+1:]))
            variants.append("".join(chars[:i] + [r"(?:\w|[\W_]+)"] + chars[i:]))
        variants.append("".join(chars) + r"\w")
    return r"(?<!\w)(?:" + "|".join(variants) + r")(?!\w)"


def lexical_score(query: str, text: str, max_edits: int = 1) -> float:
    text = unicodedata.normalize("NFC", str(text))
    if re.search(phrase_pattern(query), text, re.IGNORECASE):
        return 1.0
    if max_edits and re.search(phrase_pattern(query, 1), text, re.IGNORECASE):
        return 0.8
    return 0.0
