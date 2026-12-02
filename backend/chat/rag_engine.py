"""Hybrid RAG (Retrieval-Augmented Generation) Engine for Mai Delivery Chatbot.

Combines:
1. Multi-source Knowledge Indexing (`data/faq.json` + structured chunks from `data/bang_phi.json`)
2. TF-IDF Word & Char N-Gram Vector Cosine Similarity (accented + unaccented Vietnamese)
3. Okapi BM25 Lexical Scoring
4. Domain-Entity-Aware Fuzzy Phrase Matching (RapidFuzz)
5. Conversational Follow-up Query Rewriting
6. Grounded Multi-Chunk Synthesis with Source Citations & Hallucination Guardrails
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rapidfuzz import fuzz

from .preprocessor import normalize_text, remove_diacritics

CATEGORY_LABELS = {
    "phi_ship": "Biểu phí vận chuyển",
    "thoi_gian": "Thời gian toàn trình",
    "khu_vuc": "Phạm vi 63 tỉnh thành",
    "cod": "Thu hộ COD",
    "bao_hiem": "Bảo hiểm hàng hóa",
    "hang_hu": "Bồi thường & Khiếu nại",
    "huy_don": "Chính sách hủy đơn",
    "thanh_toan": "Phương thức thanh toán",
    "chung": "Quy định vận chuyển",
}

SPECIFIC_ENTITIES = [
    ("nội thành", ["nội thành", "trong thành phố"]),
    ("ngoại thành", ["ngoại thành", "vùng ven"]),
    ("liên tỉnh", ["liên tỉnh", "ngoại tỉnh", "tỉnh khác", "toàn quốc", "đi tỉnh", "ship tỉnh"]),
    ("hỏa tốc", ["hỏa tốc", "siêu tốc", "giao gấp", "2-4 giờ"]),
    ("cod", ["cod", "thu hộ", "cash on delivery", "tiền thu hộ"]),
    ("bảo hiểm", ["bảo hiểm", "khai giá", "giá trị khai báo"]),
    ("bồi thường", ["bồi thường", "đền bù", "hư hỏng", "thất lạc", "mất hàng", "bể vỡ"]),
    ("dễ vỡ", ["dễ vỡ", "gốm sứ", "thủy tinh", "dễ bể", "mỏng manh"]),
    ("cuối tuần", ["cuối tuần", "thứ 7", "thứ bảy", "chủ nhật", "ngày nghỉ"]),
    ("cân nặng", ["30kg", "tối đa bao nhiêu kg", "quá khổ", "kích thước", "nặng tối đa"]),
    ("đóng gói", ["đóng gói", "đóng thùng", "bọc hàng", "carton", "xốp"]),
    ("đổi địa chỉ", ["đổi địa chỉ", "sai địa chỉ", "sửa địa chỉ", "đổi nơi nhận"]),
    ("khuyến mãi", ["khuyến mãi", "voucher", "giảm giá", "ưu đãi", "discount"]),
    ("thanh toán", ["hình thức thanh toán", "thanh toán bằng", "momo", "zalopay", "vietqr"]),
    ("lấy hàng", ["đến lấy hàng", "bao lâu lấy", "khi nào lấy", "thời gian lấy"]),
    ("shipper", ["không liên lạc", "không nghe máy", "gọi tài xế", "liên hệ shipper"]),
    ("hàng cấm", ["hàng cấm", "cấm gửi", "chất nổ", "không nhận gửi"]),
]


def _tokenize_vi(text: str, strip_accents: bool = False) -> List[str]:
    cleaned = text.lower().strip()
    if strip_accents:
        cleaned = remove_diacritics(cleaned)
    words = re.findall(r"[a-z0-9à-ỹ]+", cleaned)
    # Add word bigrams for stronger Vietnamese compound word semantics
    bigrams = [f"{words[i]}_{words[i + 1]}" for i in range(len(words) - 1)]
    return words + bigrams


class RAGEngine:
    """Hybrid Vector + BM25 + Fuzzy RAG engine over FAQ and Pricing Knowledge Base."""

    def __init__(
        self,
        faq_path: str = "data/faq.json",
        pricing_path: str = "data/bang_phi.json",
    ):
        base_dir = Path(__file__).resolve().parent.parent.parent
        self.faq_file = Path(faq_path) if Path(faq_path).is_absolute() else base_dir / faq_path
        self.pricing_file = (
            Path(pricing_path) if Path(pricing_path).is_absolute() else base_dir / pricing_path
        )

        self.documents: List[Dict[str, Any]] = []
        self._load_knowledge_base()
        self._build_vector_and_bm25_index()

    def _load_knowledge_base(self) -> None:
        with open(self.faq_file, "r", encoding="utf-8") as f:
            faqs = json.load(f)

        for item in faqs:
            self.documents.append(
                {
                    "doc_id": f"FAQ-{item['id']:02d}",
                    "id": item["id"],
                    "title": item["question"],
                    "question": item["question"],
                    "related_questions": item.get("related_questions", []),
                    "answer": item["answer"],
                    "keywords": item.get("keywords", []),
                    "category": item.get("category", "chung"),
                    "source_type": "faq",
                }
            )

        # Synthesize structured pricing documents directly from bang_phi.json
        if self.pricing_file.exists():
            with open(self.pricing_file, "r", encoding="utf-8") as f:
                pricing = json.load(f)

            br = pricing.get("base_rates", {})
            dt = pricing.get("delivery_time", {})
            ws = pricing.get("weight_surcharge", [])
            ws_str = ", ".join(
                f"trên {b['from_kg']}–{b['to_kg']}kg (+{b['fee']:,}đ)"
                for b in ws
                if b["fee"] > 0
            )
            self.documents.append(
                {
                    "doc_id": "PRICE-01",
                    "id": 101,
                    "title": "Bảng giá chi tiết Nội thành, Ngoại thành, Liên tỉnh và Phụ phí cân nặng",
                    "question": "Bảng giá chi tiết các gói cước và phụ phí cân nặng?",
                    "related_questions": [
                        "Chi tiết bảng giá ship đầy đủ?",
                        "So sánh giá gói tiêu chuẩn, giao nhanh và hỏa tốc?",
                    ],
                    "answer": (
                        f"Bảng cước chuẩn (≤ 1kg): "
                        f"• Nội thành: Tiêu chuẩn {br['noi_thanh']['tieu_chuan']:,}đ ({dt['noi_thanh']['tieu_chuan']}), "
                        f"Giao nhanh {br['noi_thanh']['nhanh']:,}đ ({dt['noi_thanh']['nhanh']}), "
                        f"Hỏa tốc {br['noi_thanh']['hoa_toc']:,}đ ({dt['noi_thanh']['hoa_toc']}). "
                        f"• Ngoại thành: Tiêu chuẩn {br['ngoai_thanh']['tieu_chuan']:,}đ ({dt['ngoai_thanh']['tieu_chuan']}), "
                        f"Giao nhanh {br['ngoai_thanh']['nhanh']:,}đ ({dt['ngoai_thanh']['nhanh']}), "
                        f"Hỏa tốc {br['ngoai_thanh']['hoa_toc']:,}đ ({dt['ngoai_thanh']['hoa_toc']}). "
                        f"• Liên tỉnh: Tiêu chuẩn {br['lien_tinh']['tieu_chuan']:,}đ ({dt['lien_tinh']['tieu_chuan']}), "
                        f"Giao nhanh {br['lien_tinh']['nhanh']:,}đ ({dt['lien_tinh']['nhanh']}). "
                        f"Phụ phí vượt 1kg: {ws_str}."
                    ),
                    "keywords": ["bảng giá chi tiết", "biểu phí đầy đủ", "so sánh gói cước", "phụ phí khối lượng"],
                    "category": "phi_ship",
                    "source_type": "pricing_table",
                }
            )

    def _build_vector_and_bm25_index(self) -> None:
        self.doc_tokens: List[List[str]] = []
        self.doc_freqs: Counter = Counter()
        total_len = 0

        for doc in self.documents:
            corpus_text = " ".join(
                [
                    doc["question"] * 2,
                    " ".join(doc.get("related_questions", [])),
                    " ".join(doc.get("keywords", [])) * 2,
                    doc["answer"],
                ]
            )
            toks = _tokenize_vi(corpus_text, strip_accents=False) + _tokenize_vi(
                corpus_text, strip_accents=True
            )
            self.doc_tokens.append(toks)
            total_len += len(toks)
            for unique_tok in set(toks):
                self.doc_freqs[unique_tok] += 1

        self.num_docs = max(len(self.documents), 1)
        self.avg_dl = total_len / self.num_docs if self.num_docs else 1.0

        # Precompute TF-IDF unit vectors for dense-like cosine similarity
        self.idf: Dict[str, float] = {
            tok: math.log((self.num_docs + 1) / (df + 0.5)) + 1.0
            for tok, df in self.doc_freqs.items()
        }
        self.doc_vectors: List[Dict[str, float]] = []
        for toks in self.doc_tokens:
            tf = Counter(toks)
            vec: Dict[str, float] = {}
            norm_sq = 0.0
            for tok, cnt in tf.items():
                w = (1.0 + math.log(cnt)) * self.idf.get(tok, 1.0)
                vec[tok] = w
                norm_sq += w * w
            norm = math.sqrt(norm_sq) or 1.0
            self.doc_vectors.append({k: v / norm for k, v in vec.items()})

    def _cosine_score(self, q_tokens: List[str], doc_idx: int) -> float:
        if not q_tokens:
            return 0.0
        tf = Counter(q_tokens)
        q_vec: Dict[str, float] = {}
        norm_sq = 0.0
        for tok, cnt in tf.items():
            if tok in self.idf:
                w = (1.0 + math.log(cnt)) * self.idf[tok]
                q_vec[tok] = w
                norm_sq += w * w
        if norm_sq == 0.0:
            return 0.0
        q_norm = math.sqrt(norm_sq)
        d_vec = self.doc_vectors[doc_idx]
        dot = sum((w / q_norm) * d_vec.get(tok, 0.0) for tok, w in q_vec.items())
        return max(0.0, min(1.0, dot))

    def _bm25_score(self, q_tokens: List[str], doc_idx: int, k1: float = 1.5, b: float = 0.75) -> float:
        toks = self.doc_tokens[doc_idx]
        dl = len(toks)
        tf = Counter(toks)
        score = 0.0
        for tok in set(q_tokens):
            if tok not in tf:
                continue
            df = self.doc_freqs.get(tok, 0)
            idf = math.log((self.num_docs - df + 0.5) / (df + 0.5) + 1.0)
            freq = tf[tok]
            denom = freq + k1 * (1.0 - b + b * (dl / self.avg_dl))
            score += idf * (freq * (k1 + 1.0)) / denom
        return score

    def _fuzzy_and_entity_score(self, query: str, doc: Dict[str, Any]) -> float:
        q_norm = normalize_text(query).lower().strip()
        q_nodia = remove_diacritics(q_norm)

        questions = [doc["question"], *doc.get("related_questions", [])]
        best_q = max(
            max(
                fuzz.token_sort_ratio(q_norm, q.lower()) * 0.6
                + fuzz.token_set_ratio(q_norm, q.lower()) * 0.4,
                (
                    fuzz.token_sort_ratio(q_nodia, remove_diacritics(q.lower())) * 0.6
                    + fuzz.token_set_ratio(q_nodia, remove_diacritics(q.lower())) * 0.4
                )
                * 0.95,
            )
            for q in questions
        )

        matching_kws = 0
        kw_max_score = 0.0
        for kw in doc.get("keywords", []):
            kw_norm = kw.lower().strip()
            kw_nodia = remove_diacritics(kw_norm)
            if len(kw_norm) >= 3 and (kw_norm in q_norm or kw_nodia in q_nodia):
                matching_kws += 1
                kw_ratio = min(1.0, len(kw_norm) / max(len(q_norm), 1))
                kw_score = 76.0 + kw_ratio * 24.0
                kw_max_score = max(kw_max_score, kw_score)
            else:
                s_kw = fuzz.token_sort_ratio(q_norm, kw_norm)
                kw_max_score = max(kw_max_score, s_kw * 0.82)

        if matching_kws > 1:
            kw_max_score = min(100.0, kw_max_score + (matching_kws - 1) * 10.0)

        base_fuzzy = max(best_q, kw_max_score)

        # Specific domain entity alignment boost (prevents generic FAQ #1 stealing specific queries)
        doc_blob = (
            doc["question"]
            + " "
            + " ".join(doc.get("related_questions", []))
            + " "
            + " ".join(doc.get("keywords", []))
        ).lower()
        doc_blob_nodia = remove_diacritics(doc_blob)

        entity_boost = 0.0
        for canonical, aliases in SPECIFIC_ENTITIES:
            query_has = any(
                a in q_norm or remove_diacritics(a) in q_nodia for a in aliases
            )
            if query_has:
                doc_has = any(
                    a in doc_blob or remove_diacritics(a) in doc_blob_nodia for a in aliases
                )
                if doc_has:
                    entity_boost += 12.0
                elif doc.get("id") == 1:
                    # Penalize generic overview FAQ #1 when user asks about a specific region/feature
                    entity_boost -= 10.0

        return max(0.0, min(100.0, base_fuzzy + entity_boost))

    def rewrite_followup_query(
        self, query: str, context: Optional[Dict[str, Any]] = None
    ) -> str:
        """Expand short elliptical follow-up queries using recent conversation context."""
        if not context:
            return query
        q_lower = query.lower().strip()
        words = q_lower.split()
        if len(words) > 9:
            return query

        followup_markers = [
            "còn ", "thế còn", "vậy còn", "thì sao", "như nào", "bao nhiêu",
            "mấy ngày", "bao lâu", "gói nhanh", "hỏa tốc", "tiêu chuẩn",
            "nội thành", "ngoại thành", "liên tỉnh",
        ]
        if not any(m in q_lower for m in followup_markers):
            return query

        last_topic = context.get("last_rag_category")
        # If user asks "còn ngoại thành thì sao?" right after asking about shipping fee or delivery time
        if any(r in q_lower for r in ["nội thành", "ngoại thành", "liên tỉnh", "tỉnh khác"]):
            if last_topic == "phi_ship" and "phí" not in q_lower and "giá" not in q_lower:
                return f"Phí giao hàng {query}"
            if last_topic == "thoi_gian" and "bao lâu" not in q_lower and "ngày" not in q_lower:
                return f"Thời gian giao hàng {query}"
        return query

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        threshold: int = 60,
        context: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Retrieve top-K relevant knowledge chunks using Hybrid Vector + BM25 + Fuzzy scoring."""
        if not query or not query.strip():
            return []

        effective_query = self.rewrite_followup_query(query, context)
        q_norm = normalize_text(effective_query)
        q_low = q_norm.lower()

        # Domain relevance gate: ensure query has at least one logistics/service concept
        domain_terms = [
            "giao", "ship", "hàng", "đơn", "phí", "cước", "giá", "tiền", "cod", "thu hộ",
            "bảo hiểm", "bồi thường", "đền", "vỡ", "hỏng", "mất", "thất lạc", "kg", "cân",
            "kích thước", "quá khổ", "nội thành", "ngoại thành", "liên tỉnh", "tỉnh",
            "hỏa tốc", "nhanh", "tiêu chuẩn", "shipper", "tài xế", "bưu tá", "lấy hàng",
            "địa chỉ", "thanh toán", "chuyển khoản", "vietqr", "momo", "zalopay", "ví",
            "đóng gói", "đóng thùng", "carton", "xốp", "khuyến mãi", "voucher", "giảm giá",
            "ưu đãi", "khiếu nại", "hủy", "cuối tuần", "thứ 7", "thứ bảy", "chủ nhật",
            "bao lâu", "mấy ngày", "cấm gửi", "tra cứu", "tracking",
        ]
        if not any(dt in q_low or remove_diacritics(dt) in remove_diacritics(q_low) for dt in domain_terms):
            return []

        q_tokens = _tokenize_vi(q_norm, strip_accents=False) + _tokenize_vi(
            q_norm, strip_accents=True
        )

        bm25_raw = [self._bm25_score(q_tokens, i) for i in range(len(self.documents))]
        max_bm25 = max(bm25_raw) if bm25_raw and max(bm25_raw) > 0 else 1.0

        scored: List[Tuple[float, Dict[str, Any]]] = []
        for i, doc in enumerate(self.documents):
            cos = self._cosine_score(q_tokens, i) * 100.0
            bm25_norm = (bm25_raw[i] / max_bm25) * 100.0 if bm25_raw[i] > 0 else 0.0
            fuzzy = self._fuzzy_and_entity_score(q_norm, doc)

            # Hybrid fusion: prioritize high-precision fuzzy/entity match, reinforced by semantic vector + BM25
            hybrid_score = max(
                fuzzy,
                0.55 * fuzzy + 0.25 * cos + 0.20 * bm25_norm,
            )
            # Guard against out-of-scope false positives (e.g. weather/capital questions)
            if fuzzy < 52 and cos < 35:
                hybrid_score = min(hybrid_score, 45.0)

            if hybrid_score >= threshold:
                scored.append((hybrid_score, doc))

        scored.sort(key=lambda x: x[0], reverse=True)
        results = []
        for sc, doc in scored[:top_k]:
            results.append(
                {
                    **doc,
                    "score": int(round(min(100.0, sc))),
                    "category_label": CATEGORY_LABELS.get(doc["category"], "Tri thức dịch vụ"),
                }
            )
        return results

    def retrieve_dense_embedding(self, query: str, threshold: float = 0.28) -> Optional[Tuple[Dict[str, Any], float]]:
        """Vector cosine similarity retrieval over TF-IDF n-gram embeddings."""
        if not query or not query.strip():
            return None
        q_norm = normalize_text(query)
        q_tokens = _tokenize_vi(q_norm, False) + _tokenize_vi(q_norm, True)
        best_idx = -1
        best_sim = 0.0
        for i in range(len(self.documents)):
            sim = self._cosine_score(q_tokens, i)
            if sim > best_sim:
                best_sim = sim
                best_idx = i
        if best_idx < 0 or best_sim < threshold:
            return None
        return (self.documents[best_idx], round(best_sim, 4))

    @staticmethod
    def extract_allowed_numbers(chunks: List[Dict[str, Any]]) -> List[int]:
        nums = set()
        for ch in chunks:
            text = ch.get("answer", "")
            for raw in re.findall(r"\d[\d.,]*", text):
                cleaned = raw.replace(",", "").replace(".", "")
                if cleaned.isdigit():
                    nums.add(int(cleaned))
        return sorted(nums)

    @staticmethod
    def build_citations(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        citations = []
        for ch in chunks:
            citations.append(
                {
                    "doc_id": ch["doc_id"],
                    "title": ch["title"],
                    "category": ch.get("category_label", "Tri thức dịch vụ"),
                    "score": ch["score"],
                    "snippet": ch["answer"],
                }
            )
        return citations

    def synthesize_grounded_answer(self, query: str, chunks: List[Dict[str, Any]]) -> str:
        """Deterministically synthesize 1 or 2 complementary retrieved chunks without hallucination."""
        if not chunks:
            return ""
        primary = chunks[0]
        # Check if secondary chunk brings complementary domain information for a compound question
        if len(chunks) >= 2:
            secondary = chunks[1]
            if (
                secondary["score"] >= 76
                and secondary["category"] != primary["category"]
                and abs(primary["score"] - secondary["score"]) <= 15
            ):
                return f"{primary['answer']}\n\n📌 **Thông tin bổ sung ({secondary['category_label']}):** {secondary['answer']}"
        return primary["answer"]
