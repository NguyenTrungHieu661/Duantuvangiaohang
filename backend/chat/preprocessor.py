import re
import unicodedata

# Common Vietnamese abbreviations/slang mapping
SLANG_MAP = {
    "k": "không",
    "ko": "không",
    "dc": "được",
    "đc": "được",
    "mk": "mình",
    "ms": "mới",
    "nc": "nói chuyện",
    "ib": "inbox",
    "rep": "trả lời",
    "ship": "giao hàng",
    "b": "bạn",
    "bn": "bao nhiêu",
    "bnh": "bao nhiêu",
    "tks": "cảm ơn",
    "thanks": "cảm ơn",
    "ok": "đồng ý",
    "oke": "đồng ý",
    "a": "anh",
    "e": "em",
    "c": "chị",
    "dt": "điện thoại",
    "sdt": "số điện thoại",
    "đt": "điện thoại",
    "ntn": "như thế nào",
    "lm": "làm",
    "lms": "làm sao",
    "gd": "giao dịch",
    "nh": "ngân hàng",
    "tk": "tài khoản",
    "trc": "trước",
    "sd": "sử dụng",
    "vs": "với",
    "r": "rồi",
    "d": "dạ",
    "cx": "cũng",
    "j": "gì",
    "z": "vậy",
    "v": "vậy",
    "bik": "biết",
    "bit": "biết",
    "hk": "không",
}


def remove_diacritics(text: str) -> str:
    """Remove Vietnamese diacritics for fuzzy matching."""
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def expand_slang(text: str) -> str:
    """Expand common Vietnamese abbreviations."""
    words = text.split()
    expanded = []
    for word in words:
        clean = word.lower().strip(".,!?;:\"'")
        if clean in SLANG_MAP:
            expanded.append(SLANG_MAP[clean])
        else:
            expanded.append(word)
    return " ".join(expanded)


def normalize_text(text: str) -> str:
    """Full text normalization pipeline."""
    text = text.strip()
    text = re.sub(r"\s+", " ", text)
    text = expand_slang(text)
    return text


def extract_phone_number(text: str) -> str | None:
    """Extract Vietnamese phone number from text."""
    # Find all contiguous digit blocks (allowing spaces, dots, hyphens, underscores)
    digits_clean = re.sub(r"[\s._-]", "", text)
    patterns = [
        r"0[35789]\d{8}",  # Mobile 10-digits
        r"02\d{9}",        # Landline 11-digits
    ]
    for pattern in patterns:
        match = re.search(pattern, digits_clean)
        if match:
            return match.group()
    return None


def mask_phone(phone: str) -> str:
    """Mask phone number for privacy: 0901234567 -> 090****567"""
    if len(phone) >= 10:
        return phone[:3] + "****" + phone[-3:]
    return phone


def extract_order_code(text: str) -> str | None:
    """Extract order code from text (GH-YYMMDD-XXXX)."""
    match = re.search(r"GH-\d{6}-\d{4}", text.upper().replace(" ", ""))
    if match:
        return match.group()
    return None


def detect_frustration(text: str) -> bool:
    """
    Detect genuine customer frustration or anger.
    Carefully distinguishes angry sentiment from normal policy questions.
    """
    text_lower = text.lower().strip()

    # If it's clearly a question about policy, don't flag as frustration
    is_policy_inquiry = any(
        q in text_lower for q in [
            "như thế nào", "thế nào", "sao ạ", "thì sao", "làm sao để",
            "cho hỏi", "quy định", "chính sách", "nếu bị", "có được không"
        ]
    )

    strong_frustration_phrases = [
        "lừa đảo", "scam", "bực mình", "bực thật", "rất bực", "quá bực",
        "dịch vụ tệ", "quá tệ", "tệ quá", "làm ăn tệ", "mất hàng rồi",
        "mất hàng của tôi", "làm mất hàng", "chậm quá", "quá chậm",
        "vô trách nhiệm", "đền tiền", "khởi kiện", "kiện ra tòa", "đi kiện",
        "báo công an", "tào lao", "chửi", "ăn cướp", "đm", "vcl", "wtf", "trash", "khốn nạn"
    ]

    for phrase in strong_frustration_phrases:
        if phrase in text_lower:
            # If inquiry phrase present, ensure it's not a general question like "nếu mất hàng thì sao"
            if is_policy_inquiry and phrase in ["mất hàng", "kiện", "đền"]:
                continue
            return True

    return False
