"""LLM client abstraction with Gemini API, circuit-breaker, RAG synthesis, and rule-based NLU."""

from __future__ import annotations

import json
import logging
import re
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from .chat.preprocessor import extract_phone_number
from .config import get_settings

logger = logging.getLogger(__name__)

KNOWN_LOCATIONS = [
    "Hồ Chí Minh", "TP.HCM", "TPHCM", "Sài Gòn", "Hà Nội", "Đà Nẵng", "Hải Phòng", "Cần Thơ",
    "Bình Dương", "Đồng Nai", "Bà Rịa - Vũng Tàu", "Vũng Tàu", "Bắc Ninh", "Hưng Yên", "Hải Dương",
    "Quảng Ninh", "Thanh Hóa", "Nghệ An", "Hà Tĩnh", "Quảng Bình", "Quảng Trị", "Thừa Thiên Huế", "Huế",
    "Quảng Nam", "Quảng Ngãi", "Bình Định", "Quy Nhơn", "Phú Yên", "Khánh Hòa", "Nha Trang",
    "Ninh Thuận", "Bình Thuận", "Kon Tum", "Gia Lai", "Pleiku", "Đắk Lắk", "Buôn Ma Thuột",
    "Đắk Nông", "Lâm Đồng", "Đà Lạt", "Bình Phước", "Tây Ninh", "Long An", "Đồng Tháp",
    "Tiền Giang", "An Giang", "Bến Tre", "Vĩnh Long", "Trà Vinh", "Hậu Giang", "Kiên Giang",
    "Phú Quốc", "Sóc Trăng", "Bạc Liêu", "Cà Mau", "Vĩnh Phúc", "Thái Bình", "Nam Định",
    "Hà Nam", "Ninh Bình", "Hà Giang", "Cao Bằng", "Lào Cai", "Bắc Kạn", "Lạng Sơn",
    "Tuyên Quang", "Yên Bái", "Thái Nguyên", "Phú Thọ", "Bắc Giang", "Lai Châu", "Điện Biên",
    "Sơn La", "Hòa Bình",
]

ITEM_KEYWORDS = [
    ("Hàng dễ vỡ", ["dễ vỡ", "gốm sứ", "thủy tinh", "chai lọ", "bình hoa", "ly cốc"]),
    ("Điện tử", ["điện tử", "laptop", "điện thoại", "máy tính", "tai nghe", "linh kiện", "ipad"]),
    ("Quần áo", ["quần áo", "thời trang", "váy", "áo", "giày dép", "túi xách"]),
    ("Thực phẩm", ["đồ ăn", "thực phẩm", "bánh kẹo", "đặc sản", "trái cây", "cà phê", "hải sản khô"]),
    ("Mỹ phẩm", ["mỹ phẩm", "son", "kem dưỡng", "nước hoa", "dầu gội"]),
    ("Tài liệu", ["tài liệu", "hồ sơ", "giấy tờ", "sách", "hợp đồng"]),
]


class BaseLLMClient(ABC):
    """Abstract interface for LLM client to easily switch models."""

    @abstractmethod
    async def classify_intent(self, user_message: str, context: Optional[str] = None) -> str:
        pass

    @abstractmethod
    async def extract_order_info(self, user_message: str, current_data: Dict[str, Any]) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def rephrase_faq(self, question: str, answer: str, user_query: str) -> str:
        pass

    @abstractmethod
    async def synthesize_rag(
        self,
        user_query: str,
        chunks: List[Dict[str, Any]],
        history: Optional[List[Dict[str, Any]]] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> str:
        pass

    @abstractmethod
    async def answer_with_memory(
        self, user_message: str, history: List[Dict[str, Any]], context: Dict[str, Any]
    ) -> str:
        pass

    @abstractmethod
    def safe_check(self, text: str, allowed_numbers: List[int]) -> str:
        pass


class GeminiLLMClient(BaseLLMClient):
    """Gemini API implementation with fast circuit-breaker and deterministic fallback."""

    def __init__(self, api_key: Optional[str] = None):
        settings = get_settings()
        self.api_key = api_key or settings.GEMINI_API_KEY
        self.client = None
        self._cooldown_until: float = 0.0
        if self.api_key and self.api_key != "your-gemini-api-key-here":
            try:
                from google import genai
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:
                logger.warning(f"Could not initialize Google GenAI Client: {e}")
                self.client = None

    def _is_available(self) -> bool:
        return self.client is not None and time.time() >= self._cooldown_until

    def _trip_circuit_if_network_error(self, exc: Exception) -> None:
        err_str = str(exc).lower()
        if any(k in err_str for k in ["getaddrinfo", "connect", "timeout", "network", "quota", "429", "api_key_invalid"]):
            # Avoid blocking subsequent turns for 90s when offline or rate-limited
            self._cooldown_until = time.time() + 90.0

    async def classify_intent(self, user_message: str, context: Optional[str] = None) -> str:
        if self._is_available():
            try:
                prompt = f"""Bạn là trợ lý AI phân loại ý định khách hàng dịch vụ giao hàng.
Các ý định hợp lệ duy nhất:
- chao_hoi
- hoi_faq
- bao_gia
- dat_don
- tra_cuu_don
- huy_don
- khieu_nai
- gap_nhan_vien
- ngoai_pham_vi

Tin nhắn khách hàng: "{user_message}"
Chỉ trả về ĐÚNG 1 từ tên ý định ở trên, không thêm bất kỳ ký tự nào khác."""
                response = self.client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                )
                intent = response.text.strip().lower()
                valid_intents = [
                    "chao_hoi", "hoi_faq", "bao_gia", "dat_don",
                    "tra_cuu_don", "huy_don", "khieu_nai", "gap_nhan_vien", "ngoai_pham_vi"
                ]
                for v in valid_intents:
                    if v in intent:
                        return v
            except Exception as e:
                self._trip_circuit_if_network_error(e)
                logger.warning(f"Gemini intent classification fallback: {e}")

        from .chat.intent import classify_intent
        return classify_intent(user_message)

    @staticmethod
    def _extract_route_rule_based(user_message: str) -> Dict[str, str]:
        """Extract pickup and delivery locations from Vietnamese route expressions."""
        out: Dict[str, str] = {}
        # Pattern: từ <A> (đến|đi|tới|vào|ra|sang|qua) <B>
        route_match = re.search(
            r"\btừ\s+([^,.;\n]+?)\s+(?:đến|đi|tới|vào|ra|sang|qua)\s+([^,.;\n]+?)(?=(?:\s+(?:cho|giao\s+nhanh|tiêu\s+chuẩn|hỏa\s+tốc|không\s+cod|ko\s+cod|cod|thu\s+hộ|nặng|\d+\s*kg)|[,.;]|$))",
            user_message,
            re.IGNORECASE,
        )
        if route_match:
            p_cand = route_match.group(1).strip(" -:")
            d_cand = route_match.group(2).strip(" -:")
            if 2 <= len(p_cand) <= 80:
                out["pickup_address"] = p_cand
            if 2 <= len(d_cand) <= 80:
                out["delivery_address"] = d_cand
            return out

        # Pattern: <City A> đi/đến/vào <City B>
        found_locs = []
        msg_low = user_message.lower()
        for loc in KNOWN_LOCATIONS:
            idx = msg_low.find(loc.lower())
            if idx != -1:
                found_locs.append((idx, loc))
        found_locs.sort(key=lambda x: x[0])
        # Deduplicate overlapping substrings
        distinct: List[Tuple[int, str]] = []
        for idx, loc in found_locs:
            if not distinct or idx >= distinct[-1][0] + len(distinct[-1][1]):
                distinct.append((idx, loc))
        if len(distinct) >= 2 and any(
            sep in msg_low for sep in [" đi ", " đến ", " vào ", " tới ", " ra ", " sang ", "->"]
        ):
            out["pickup_address"] = distinct[0][1]
            out["delivery_address"] = distinct[1][1]
        return out

    async def extract_order_info(self, user_message: str, current_data: Dict[str, Any]) -> Dict[str, Any]:
        extracted: Dict[str, Any] = {}

        if self._is_available():
            try:
                prompt = f"""Trích xuất thông tin đặt giao hàng từ tin nhắn sau sang JSON.
Các trường cần trích xuất (CHỈ trả về trường có thông tin thực tế rõ ràng trong tin nhắn, tuyệt đối KHÔNG tự suy đoán):
- pickup_address (địa chỉ lấy hàng cụ thể, KHÔNG lấy câu ý định chung như "tôi muốn gửi hàng")
- delivery_address (địa chỉ giao hàng cụ thể)
- receiver_name (tên người nhận)
- receiver_phone (số điện thoại người nhận - 10 chữ số)
- item_type (loại hàng hóa: quần áo, thực phẩm, mỹ phẩm, điện tử, đồ dễ vỡ...)
- weight_kg (cân nặng float, ví dụ 1.5)
- service_type (tieu_chuan, nhanh, hoặc hoa_toc)
- cod_amount (tiền thu hộ COD float; CHỈ trả về khi tin nhắn có nhắc rõ đến thu hộ/COD, tuyệt đối KHÔNG tự điền 0 nếu khách chưa nhắc đến COD)
- needs_insurance (boolean true/false, chỉ khi khách nhắc bảo hiểm)

Tin nhắn: "{user_message}"
Trả về JSON thuần túy, không có markdown formatting."""
                response = self.client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                )
                text = response.text.strip()
                if "```json" in text:
                    text = text.split("```json")[1].split("```")[0].strip()
                elif "```" in text:
                    text = text.split("```")[1].split("```")[0].strip()
                data = json.loads(text)
                if isinstance(data, dict):
                    clean_data = {k: v for k, v in data.items() if v is not None and v != ""}
                    # Guard against LLM returning cod_amount=0 when user didn't mention COD/thu hộ/0
                    if clean_data.get("cod_amount") == 0 and not re.search(
                        r"\b(?:cod|thu hộ|không thu|ko thu|0\s*đ)\b|^0$", user_message.lower()
                    ):
                        clean_data.pop("cod_amount", None)
                    # Guard against LLM treating generic intent phrase as pickup_address
                    pa = str(clean_data.get("pickup_address", "")).strip().lower()
                    if pa in ("tôi muốn gửi hàng", "muốn gửi hàng", "gửi hàng", "tạo đơn", "đặt đơn", "tôi muốn tạo đơn giao hàng"):
                        clean_data.pop("pickup_address", None)
                    extracted.update(clean_data)
            except Exception as e:
                self._trip_circuit_if_network_error(e)
                logger.warning(f"Gemini extraction fallback: {e}")

        # Deterministic rule-based extraction & validation
        msg_lower = user_message.lower()

        # Route extraction (từ A đến B)
        route_info = self._extract_route_rule_based(user_message)
        for k, v in route_info.items():
            if not extracted.get(k):
                extracted[k] = v

        # Phone & Receiver name
        phone = extract_phone_number(user_message)
        if phone:
            extracted["receiver_phone"] = phone
            if not extracted.get("receiver_name"):
                recv_m = re.search(
                    r"(?:cho|người nhận(?:\s+là)?)\s+(?:anh\s+|chị\s+|bạn\s+)?([A-ZÀ-Ỹa-zà-ỹ]+(?:\s+[A-ZÀ-Ỹa-zà-ỹ]+){0,3})\s*[-:,]?\s*0\d{8,9}",
                    user_message,
                    re.IGNORECASE,
                )
                if recv_m:
                    extracted["receiver_name"] = recv_m.group(1).strip().title()

        # Item type
        if not extracted.get("item_type"):
            for canonical_item, kws in ITEM_KEYWORDS:
                if any(kw in msg_lower for kw in kws):
                    extracted["item_type"] = canonical_item
                    if canonical_item in ("Hàng dễ vỡ", "Điện tử") and "không bảo hiểm" not in msg_lower:
                        if "cần bh" in msg_lower or "có bảo hiểm" in msg_lower:
                            extracted["needs_insurance"] = True
                    break

        # Weight
        weight_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:kg|kí|ký|kilogram)", msg_lower)
        if "dưới 1kg" in msg_lower or "< 1kg" in msg_lower:
            extracted["weight_kg"] = 0.5
        elif "1-3kg" in msg_lower or "1 đến 3kg" in msg_lower:
            extracted["weight_kg"] = 2.0
        elif "3-5kg" in msg_lower or "3 đến 5kg" in msg_lower:
            extracted["weight_kg"] = 4.0
        elif "trên 5kg" in msg_lower or "> 5kg" in msg_lower:
            extracted["weight_kg"] = 6.0
        elif weight_match:
            try:
                extracted["weight_kg"] = float(weight_match.group(1).replace(",", "."))
            except ValueError:
                pass

        # Service type
        if "hỏa tốc" in msg_lower or "hoa toc" in msg_lower or "trong ngày" in msg_lower:
            extracted["service_type"] = "hoa_toc"
        elif "nhanh" in msg_lower or "giao nhanh" in msg_lower:
            extracted["service_type"] = "nhanh"
        elif "tiêu chuẩn" in msg_lower or "tieu chuan" in msg_lower or "gói thường" in msg_lower:
            extracted["service_type"] = "tieu_chuan"

        # COD
        if any(p in msg_lower for p in ["không cod", "ko cod", "không thu hộ", "ko thu hộ"]) or re.search(
            r"(?<!\d)0\s*(?:đ|đồng|vnd)\b", msg_lower
        ):
            extracted["cod_amount"] = 0.0
        else:
            cod_match = re.search(
                r"(?:cod|thu hộ|thu)\s*(\d+[\d.,]*)\s*(k|nghìn|ngàn|đ|vnd|triệu|tr)?",
                msg_lower,
            )
            if cod_match:
                unit = (cod_match.group(2) or "").strip()
                raw_num = cod_match.group(1).replace(".", "").replace(",", "")
                try:
                    num = float(raw_num)
                    if unit in ("k", "nghìn", "ngàn") and num < 100000:
                        num *= 1000
                    elif unit in ("triệu", "tr") and num < 1000:
                        num *= 1000000
                    extracted["cod_amount"] = num
                except ValueError:
                    pass

        # Insurance
        if "có bảo hiểm" in msg_lower or "cần bảo hiểm" in msg_lower or "(cần bh)" in msg_lower:
            extracted["needs_insurance"] = True
        elif "không bảo hiểm" in msg_lower or "không cần bảo hiểm" in msg_lower:
            extracted["needs_insurance"] = False

        result = dict(current_data)
        result.update(extracted)
        return result

    async def rephrase_faq(self, question: str, answer: str, user_query: str) -> str:
        """Rephrase medium-confidence FAQ with polite Mai persona and strict grounding."""
        if self._is_available():
            try:
                from .chat.rag_engine import RAGEngine
                allowed = RAGEngine.extract_allowed_numbers([{"answer": answer}])
                prompt = f"""Bạn là Mai, trợ lý ảo tư vấn giao hàng thân thiện, xưng em và gọi khách là anh/chị.
Khách hỏi: "{user_query}"
Thông tin chính xác từ kho tri thức RAG:
- Câu hỏi chuẩn: "{question}"
- Nội dung chuẩn: "{answer}"

Nhiệm vụ:
1. Hỏi nhẹ xem có phải anh/chị đang quan tâm nội dung trên không.
2. Trả lời đầy đủ các con số và chính sách từ Nội dung chuẩn, TUYỆT ĐỐI KHÔNG tự bịa số liệu ngoài văn bản gốc.
3. Ngắn gọn 2-3 câu, lịch sự."""
                response = self.client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                )
                checked = self.safe_check(response.text.strip(), allowed)
                return checked
            except Exception as e:
                self._trip_circuit_if_network_error(e)
                logger.warning(f"Gemini rephrase fallback: {e}")

        return f"Dạ có phải anh/chị đang muốn tìm hiểu về **\"{question}\"** không ạ? 😊\n\n{answer}"

    async def synthesize_rag(
        self,
        user_query: str,
        chunks: List[Dict[str, Any]],
        history: Optional[List[Dict[str, Any]]] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Synthesize grounded RAG response from top retrieved chunks + conversation context."""
        from .chat.rag_engine import RAGEngine

        deterministic = RAGEngine().synthesize_grounded_answer(user_query, chunks)
        if not chunks or not self._is_available():
            return deterministic

        try:
            allowed = list(RAGEngine.extract_allowed_numbers(chunks))
            order_ctx_note = "(Chưa có đơn hàng trong phiên)"
            last_order = (context or {}).get("last_order")
            if last_order:
                tot = last_order.get("total_fee")
                cod = last_order.get("cod_amount")
                if tot is not None:
                    allowed.append(int(tot))
                if cod is not None:
                    allowed.append(int(cod))
                order_ctx_note = (
                    f"Đơn gần nhất: {last_order.get('order_code')} | "
                    f"Trạng thái thanh toán: {last_order.get('payment_status_display') or last_order.get('payment_status')} | "
                    f"Phương thức: {last_order.get('payment_method')} | "
                    f"Tổng cước: {last_order.get('shipping_fee')}"
                )

            kb_context = "\n\n".join(
                f"[{c['doc_id']} - {c['title']}]: {c['answer']}" for c in chunks[:2]
            )
            hist_snippet = "\n".join(
                f"{'Khách' if m.get('role') == 'user' else 'Mai'}: {m.get('content', '')}"
                for m in (history or [])[-4:]
            )
            prompt = f"""Bạn là Mai - trợ lý tư vấn giao hàng thông minh (RAG). Xưng em, gọi khách là anh/chị.
Trạng thái đơn hàng hiện tại của khách trong hệ thống:
{order_ctx_note}

Lịch sử gần nhất:
{hist_snippet or '(Mới bắt đầu)'}

Tài liệu tri thức truy xuất được (GROUND TRUTH):
{kb_context}

Câu hỏi hiện tại của khách: "{user_query}"

Quy tắc bắt buộc:
- Chỉ sử dụng đúng thông tin và con số trong Tài liệu tri thức và Trạng thái đơn hàng ở trên, giữ nguyên các thuật ngữ quan trọng và định dạng số tiền (ví dụ 15,000đ, 25,000đ, Cash On Delivery, 30kg).
- Tuyệt đối không bịa thêm mức giá hay phủ nhận trạng thái đã thanh toán của khách nếu hệ thống đã ghi nhận.
- Trình bày rõ ràng, thân thiện, ngắn gọn (2-4 câu)."""
            response = self.client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
            )
            candidate = response.text.strip()
            checked = self.safe_check(candidate, allowed)
            # If safe_check sanitized it due to formatting mismatch, return deterministic grounded text
            if "tham khảo bảng giá chuẩn trên hệ thống" in checked:
                return deterministic
            return checked
        except Exception as e:
            self._trip_circuit_if_network_error(e)
            logger.warning(f"Gemini RAG synthesis fallback: {e}")
            return deterministic

    async def answer_with_memory(
        self, user_message: str, history: List[Dict[str, Any]], context: Dict[str, Any]
    ) -> str:
        """Answer queries about conversation history, orders, items, or profile with 100% precision."""
        from .chat.memory import ConversationMemory

        # Deterministic memory engine has exact access to SQLite orders, item_type, weight, cards & full Q&A log
        return ConversationMemory.answer_memory_query(user_message, context)

    def safe_check(self, text: str, allowed_numbers: List[int]) -> str:
        """
        Verify that numbers in LLM responses are not fabricated.
        Handles comma/dot formatted prices like 15,000 or 25.000 as well as raw integers.
        """
        # Strip valid years and check numeric tokens >= 1000
        cleaned_tokens = re.findall(r"\b\d{1,3}(?:[.,]\d{3})+\b|\b\d{4,9}\b", text)
        for tok in cleaned_tokens:
            raw_int = int(tok.replace(",", "").replace(".", ""))
            if raw_int not in allowed_numbers and raw_int not in (2024, 2025, 2026, 2027, 1600, 2100):
                logger.warning(f"Blocked hallucinated number: {raw_int}")
                return (
                    "Dạ, về mức phí cụ thể anh/chị vui lòng tham khảo bảng giá chuẩn trên hệ thống "
                    "hoặc để em tính phí chính xác theo địa chỉ và cân nặng kiện hàng nhé!"
                )
        return text


_llm_client: Optional[BaseLLMClient] = None


def get_llm_client() -> BaseLLMClient:
    global _llm_client
    if _llm_client is None:
        _llm_client = GeminiLLMClient()
    return _llm_client
