"""Keyword-based intent classifier for GĐ1 (will be upgraded with LLM in GĐ2)."""

import re
from .preprocessor import normalize_text, remove_diacritics

# Intent patterns with phrase priorities
INTENT_PATTERNS = {
    "huy_don": [
        "hủy đơn hàng", "hủy đơn", "hủy giao hàng", "không gửi nữa", "không ship nữa",
        "hủy vận chuyển", "bỏ đơn hàng", "bỏ đơn", "cancel order", "cancel"
    ],
    "dat_don": [
        "tôi muốn đặt đơn", "muốn đặt đơn", "đặt đơn hàng", "đặt đơn giao hàng", "đặt đơn",
        "tạo đơn giao hàng", "tạo đơn hàng", "tạo đơn", "đặt hàng", "muốn gửi hàng", "gửi hàng đi",
        "gửi hàng cho", "gửi hàng", "muốn ship hàng", "ship hàng", "giao hàng cho",
        "gửi đồ", "tạo vận đơn", "order hàng"
    ],
    "tra_cuu_don": [
        "tra cứu đơn hàng", "tra cứu đơn", "tra cứu", "tra cuu", "kiểm tra đơn hàng",
        "kiểm tra đơn", "tình trạng đơn hàng", "tình trạng đơn", "đơn hàng của tôi",
        "đơn của tôi", "mã vận đơn", "mã đơn hàng", "mã đơn", "xem đơn hàng", "xem đơn",
        "theo dõi đơn", "tracking", "đơn ở đâu", "hàng đến đâu", "kiểm tra mã"
    ],
    "bao_gia": [
        "báo giá ship", "báo giá giao hàng", "báo giá", "bao giá",
        "giá ship bao nhiêu", "phí ship bao nhiêu", "phí giao hàng bao nhiêu",
        "phí vận chuyển bao nhiêu", "giá ship", "giá giao hàng", "giá cước",
        "giá bao nhiêu", "bao nhiêu tiền ship",
        "tính tiền ship", "tính phí ship", "phí ship", "phí giao", "tính phí",
        "cước phí", "bảng giá"
    ],
    "chao_hoi": [
        "xin chào", "chào bạn", "chào em", "chào mai", "chào ad", "chào",
        "hello", "hi mai", "hey", "alo mai", "alo", "bắt đầu", "start"
    ],
    "khieu_nai": [
        "khiếu nại", "complaint", "phàn nàn", "tố cáo", "không hài lòng",
        "hàng bị hỏng", "hàng hỏng", "hàng vỡ", "mất hàng", "thất lạc",
        "giao sai hàng", "giao sai", "giao chậm quá", "giao chậm",
        "thái độ shipper", "shipper chửi"
    ],
    "gap_nhan_vien": [
        "gặp nhân viên", "nói chuyện người thật", "chuyển nhân viên",
        "nhân viên tư vấn", "tư vấn viên", "gặp tư vấn", "operator",
        "human", "agent", "hotline", "gọi điện", "tổng đài"
    ]
}


def classify_intent(text: str) -> str:
    """
    Classify user intent using precise phrase matching and weighted scoring.
    """
    raw_text = text.strip().lower()
    normalized = normalize_text(text).lower()
    no_diacritics_raw = remove_diacritics(raw_text)
    no_diacritics_norm = remove_diacritics(normalized)

    # Never treat past-memory recall or party/creator-info queries as new order requests
    past_recall_markers = [
        "nãy", "vừa rồi", "vừa gửi", "vừa đặt", "vừa tạo", "đã gửi", "đã đặt", "đã tạo",
        "hàng gì vậy", "gửi gì vậy", "gửi cái gì", "món gì", "trước đó", "nhắc lại",
        "người đặt", "người gửi", "người nhận", "người tạo", "chủ đơn",
        "ai tạo", "ai đặt", "ai gửi", "ai nhận", "là ai",
        "họ tên", "họ và tên", "tên tạo đơn", "tên đặt đơn", "tên người",
        "thông tin người", "thông tin tạo đơn", "thông tin đặt đơn", "thông tin đơn",
        "đơn giao là", "đơn gửi là", "đơn hàng là gì",
    ]
    is_past_recall = any(m in raw_text or m in normalized for m in past_recall_markers)

    # Explicit price/quote queries take precedence over order creation keywords
    if not is_past_recall and any(p in raw_text or p in normalized for p in ["báo giá", "giá ship", "giá giao hàng", "tính phí", "tính tiền ship", "phí ship"]):
        if not any(q in normalized for q in ["tính như thế nào", "tính sao", "tính ra sao", "nội thành bao nhiêu", "tỉnh khác bao nhiêu"]):
            return "bao_gia"

    # High-confidence action phrases must win before generic complaint/FAQ heuristics.
    strong_order_phrases = [
        "tạo đơn giao hàng", "đặt đơn giao hàng", "tạo đơn", "đặt đơn",
        "muốn đặt đơn", "muốn tạo đơn", "gửi hàng đi", "gửi hàng",
        "tạo vận đơn", "đặt hàng"
    ]
    if not is_past_recall:
        for phrase in strong_order_phrases:
            if phrase in normalized or remove_diacritics(phrase) in no_diacritics_norm:
                return "dat_don"

    # 1. Exact priority phrase matching (highest precision)
    for intent, patterns in INTENT_PATTERNS.items():
        if is_past_recall and intent == "dat_don":
            continue
        for pattern in patterns:
            pattern_no_dia = remove_diacritics(pattern)
            # Check exact whole phrase in raw or normalized
            if (
                pattern in raw_text
                or pattern in normalized
                or pattern_no_dia in no_diacritics_raw
                or pattern_no_dia in no_diacritics_norm
            ):
                # Avoid false positives where generic complaint tokens like 'giao'/'hàng' match
                # a service request that contains explicit order words.
                if not is_past_recall and intent == "khieu_nai" and any(
                    order_phrase in normalized for order_phrase in [
                        "tạo đơn", "đặt đơn", "gửi hàng", "ship hàng", "đặt hàng"
                    ]
                ):
                    return "dat_don"
                return intent

    # 2. Tokenized word-boundary scoring (use max per-pattern score to avoid single generic words
    # like "đặt" or "gửi" accumulating across multiple 2-word patterns)
    scores: dict[str, float] = {k: 0.0 for k in INTENT_PATTERNS}
    words = set(re.findall(r'\b\w+\b', normalized))

    for intent, patterns in INTENT_PATTERNS.items():
        if is_past_recall and intent == "dat_don":
            continue
        best_pattern_score = 0.0
        for pattern in patterns:
            p_words = set(re.findall(r'\b\w+\b', pattern))
            common = words.intersection(p_words)
            if common:
                ratio = len(common) / len(p_words)
                if ratio >= 0.5 and (len(common) >= 2 or ratio == 1.0):
                    best_pattern_score = max(best_pattern_score, ratio * len(common))
        scores[intent] = best_pattern_score

    best_intent = max(scores, key=scores.get)
    if scores[best_intent] >= 1.0:
        return best_intent

    # Check question indicators for FAQ
    question_indicators = [
        "?", "không", "bao nhiêu", "thế nào", "sao", "gì",
        "nào", "khi nào", "ở đâu", "làm sao", "được không", "có được"
    ]
    if any(q in normalized for q in question_indicators):
        return "hoi_faq"

    return "ngoai_pham_vi"
