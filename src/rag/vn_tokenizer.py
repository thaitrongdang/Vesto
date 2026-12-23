"""Vietnamese VAS financial compound-word tokenizer and deterministic BM25 sparse vectorizer."""

from __future__ import annotations

import hashlib
import re
from collections import Counter

from src.rag.schemas import SparseVectorData

SPARSE_VOCAB_SIZE = 1 << 24  # 16,777,216 buckets -> near-zero hash collisions

# Curated Vietnamese VAS accounting & finance compound terms (longest-first matching)
VAS_COMPOUND_TERMS: tuple[str, ...] = tuple(
    sorted(
        {
            "báo cáo tài chính hợp nhất",
            "báo cáo kết quả hoạt động kinh doanh",
            "báo cáo lưu chuyển tiền tệ",
            "bảng cân đối kế toán",
            "xây dựng cơ bản dở dang",
            "lưu chuyển tiền thuần",
            "tiền và tương đương tiền",
            "đầu tư tài chính ngắn hạn",
            "đầu tư tài chính dài hạn",
            "vay và nợ thuê tài chính",
            "các khoản phải thu ngắn hạn",
            "các khoản phải thu dài hạn",
            "dự phòng phải thu khó đòi",
            "dự phòng giảm giá hàng tồn kho",
            "lợi nhuận sau thuế",
            "lợi nhuận trước thuế",
            "lợi nhuận gộp",
            "biên lợi nhuận gộp",
            "biên lợi nhuận ròng",
            "doanh thu thuần",
            "giá vốn hàng bán",
            "chi phí lãi vay",
            "chi phí tài chính",
            "chi phí bán hàng",
            "chi phí quản lý doanh nghiệp",
            "tài sản ngắn hạn",
            "tài sản dài hạn",
            "tài sản cố định",
            "tài sản thế chấp",
            "tổng tài sản",
            "vốn chủ sở hữu",
            "vốn điều lệ",
            "lợi nhuận chưa phân phối",
            "nợ ngắn hạn",
            "nợ dài hạn",
            "vay ngắn hạn",
            "vay dài hạn",
            "trái phiếu doanh nghiệp",
            "trái phiếu chuyển đổi",
            "hàng tồn kho",
            "phải thu khách hàng",
            "phải thu khó đòi",
            "phải thu khác",
            "phải trả người bán",
            "dòng tiền thuần",
            "dòng tiền tự do",
            "dòng tiền kinh doanh",
            "khấu hao tài sản cố định",
            "giao dịch bên liên quan",
            "các bên liên quan",
            "rủi ro tỷ giá",
            "rủi ro thanh khoản",
            "xuất khẩu phần mềm",
            "chuyển đổi số",
            "chống bán phá giá",
        },
        key=len,
        reverse=True,
    )
)

NOTE_NUMBER_RE = re.compile(
    r"\b(thuyết\s+minh|thuyet\s+minh|tm)\s*(?:số\s*)?(\d+)\b", re.IGNORECASE
)
ROMAN_SECTION_RE = re.compile(r"\b([ivxlc]{1,4})\.(\d+)\b", re.IGNORECASE)
TOKEN_RE = re.compile(r"[0-9a-zA-ZÀ-ỹ_]+", re.UNICODE)

VN_STOPWORDS = frozenset(
    {
        "và",
        "của",
        "là",
        "các",
        "cho",
        "trong",
        "tại",
        "về",
        "với",
        "theo",
        "từ",
        "đến",
        "có",
        "được",
        "trên",
        "dưới",
        "này",
        "đó",
        "những",
        "một",
        "the",
        "and",
        "of",
        "in",
        "to",
        "for",
    }
)


def tokenize_vietnamese_financial(text: str) -> list[str]:
    """Tokenize Vietnamese financial text while keeping VAS compounds and Note IDs intact."""
    lowered = text.lower()

    # 1. Preserve Note references (e.g. 'Thuyết minh số 18' -> 'thuyết_minh_18', 'V.14' -> 'v_14')
    lowered = NOTE_NUMBER_RE.sub(lambda m: f"thuyết_minh_{m.group(2)}", lowered)
    lowered = ROMAN_SECTION_RE.sub(lambda m: f"{m.group(1).lower()}_{m.group(2)}", lowered)

    # 2. Replace curated Vietnamese VAS compound phrases with underscore-joined single tokens
    for phrase in VAS_COMPOUND_TERMS:
        if phrase in lowered:
            lowered = lowered.replace(phrase, phrase.replace(" ", "_"))

    raw_tokens = TOKEN_RE.findall(lowered)
    return [tok for tok in raw_tokens if len(tok) >= 2 and tok not in VN_STOPWORDS]


def _token_to_index(token: str) -> int:
    digest = hashlib.sha256(token.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % SPARSE_VOCAB_SIZE


def build_bm25_sparse_vector(text: str, *, k1: float = 1.5) -> SparseVectorData:
    """Convert Vietnamese financial text into a deterministic Qdrant sparse vector with BM25 TF."""
    tokens = tokenize_vietnamese_financial(text)
    if not tokens:
        return SparseVectorData()

    counts = Counter(tokens)
    index_weights: dict[int, float] = {}
    for token, tf in counts.items():
        idx = _token_to_index(token)
        # BM25 term-frequency saturation (IDF weighting is handled natively by Qdrant Modifier.IDF)
        weight = (tf * (k1 + 1.0)) / (tf + k1)
        index_weights[idx] = round(index_weights.get(idx, 0.0) + weight, 5)

    sorted_items = sorted(index_weights.items(), key=lambda pair: pair[0])
    return SparseVectorData(
        indices=[idx for idx, _ in sorted_items],
        values=[val for _, val in sorted_items],
    )
