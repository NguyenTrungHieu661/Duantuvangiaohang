"""Order State Machine: IDLE -> THU_THAP_THONG_TIN -> BAO_GIA -> XAC_NHAN -> THANH_TOAN -> HOAN_TAT."""

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from ..llm_client import get_llm_client
from .preprocessor import extract_phone_number, mask_phone
from ..tools import (
    _validate_vn_phone,
    huy_don_hang,
    kiem_tra_thanh_toan,
    tao_don_hang,
    tao_thanh_toan,
    tinh_phi_ship,
)

logger = logging.getLogger(__name__)

ORDER_STEPS = [
    "pickup_address",
    "delivery_address",
    "sender_contact",
    "receiver_contact",
    "item_type",
    "weight_kg",
    "service_type",
    "cod_amount",
]

STEP_QUESTIONS = {
    "pickup_address": (
        "Anh/chị cho em xin **địa chỉ lấy hàng** (tỉnh/thành, quận/huyện, số nhà/tên đường) nhé! 🏠",
        ["Hà Nội", "Hồ Chí Minh", "Đà Nẵng"],
    ),
    "delivery_address": (
        "Dạ, kiện hàng này sẽ được **giao đến đâu** ạ? (tỉnh/thành, quận/huyện, địa chỉ cụ thể) 📍",
        ["Nội thành", "Ngoại thành", "Tỉnh khác"],
    ),
    "sender_contact": (
        "Cho em xin **họ tên và số điện thoại người gửi (người đặt)** với ạ (VD: Trần Minh Anh - 0901234567) 👤",
        [],
    ),
    "receiver_contact": (
        "Cho em xin **tên và số điện thoại người nhận** với ạ (VD: Nguyễn Văn A - 0901234567) 📱",
        [],
    ),
    "item_type": (
        "Anh/chị gửi **loại hàng hóa gì** ạ? Và kiện này có cần mua **bảo hiểm hàng hóa** không ạ?",
        ["Quần áo", "Đồ ăn / Thực phẩm", "Điện tử (Cần BH)", "Mỹ phẩm", "Hàng dễ vỡ (Cần BH)"],
    ),
    "weight_kg": (
        "Cân nặng ước tính của kiện hàng là khoảng bao nhiêu ạ? ⚖️",
        ["Dưới 1kg", "1-3kg", "3-5kg", "Trên 5kg"],
    ),
    "service_type": (
        "Anh/chị muốn dùng gói dịch vụ nào ạ? 🚀",
        ["Tiêu chuẩn (2-3 ngày)", "Giao nhanh (1-2 ngày)", "Hỏa tốc trong ngày"],
    ),
    "cod_amount": (
        "Đơn này có cần **thu hộ tiền COD** không ạ? (Nếu có, anh/chị cho em số tiền cụ thể nhé) 💵",
        ["Không thu hộ (0đ)", "Thu hộ 200,000đ", "Thu hộ 500,000đ", "Thu hộ 1,000,000đ"],
    ),
}


class OrderStateMachine:
    """Manages multi-turn order lifecycle."""

    def __init__(self):
        self.llm = get_llm_client()

    def _get_next_missing_step(self, data: Dict[str, Any]) -> Optional[str]:
        """Find the next field that needs information."""
        if not data.get("pickup_address"):
            return "pickup_address"
        if not data.get("delivery_address"):
            return "delivery_address"
        if not (data.get("sender_name") and data.get("sender_phone")):
            return "sender_contact"
        if not (data.get("receiver_name") and data.get("receiver_phone")):
            return "receiver_contact"
        if not data.get("item_type"):
            return "item_type"
        if data.get("weight_kg") is None:
            return "weight_kg"
        if not data.get("service_type"):
            return "service_type"
        if data.get("cod_amount") is None:
            return "cod_amount"
        return None

    async def handle_turn(
        self,
        session_id: str,
        user_message: str,
        current_state: str,
        order_data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Process one conversational turn inside the order state machine."""
        order_data = dict(order_data or {})
        msg_lower = user_message.strip().lower()

        # Check for explicit cancellation
        if any(w in msg_lower for w in ["hủy tạo đơn", "hủy đặt đơn", "không đặt nữa", "thôi không đặt"]):
            return {
                "messages": ["Dạ, em đã hủy tiến trình đặt đơn theo yêu cầu của anh/chị rồi ạ. Em có thể giúp gì khác không ạ? 😊"],
                "quick_replies": ["Báo giá ship", "Tạo đơn mới", "Tra cứu đơn", "Gặp nhân viên"],
                "card": None,
                "new_state": "IDLE",
                "order_data": {},
            }

        # 1. State: THU_THAP_THONG_TIN
        if current_state == "THU_THAP_THONG_TIN":
            return await self._handle_data_collection(session_id, user_message, order_data)

        # 2. State: BAO_GIA
        elif current_state == "BAO_GIA":
            return await self._handle_quote_review(session_id, user_message, order_data)

        # 3. State: XAC_NHAN
        elif current_state == "XAC_NHAN":
            return await self._handle_confirmation(session_id, user_message, order_data)

        # 4. State: THANH_TOAN
        elif current_state == "THANH_TOAN":
            return await self._handle_payment(session_id, user_message, order_data)

        # Default fallback
        return {
            "messages": ["Anh/chị có muốn tiếp tục tạo đơn hàng không ạ?"],
            "quick_replies": ["Tiếp tục tạo đơn", "Hủy đặt đơn"],
            "card": None,
            "new_state": current_state,
            "order_data": order_data,
        }

    @staticmethod
    def _is_non_address_query(text: str) -> bool:
        """Reject obvious questions or meta-requests so they are never saved as an address."""
        low = text.strip().lower()
        if not low or "?" in low:
            return True
        non_addr_markers = (
            "thông tin người", "thông tin tạo đơn", "thông tin đơn",
            "họ tên", "họ và tên", "tên người", "tên tạo đơn", "tên đặt đơn",
            "người gửi", "người đặt", "người nhận", "người tạo", "chủ đơn",
            "ai tạo", "ai đặt", "ai gửi", "ai nhận",
            "đơn giao", "đơn gửi", "món gì", "hàng gì", "gửi gì", "kiện gì",
            "số điện thoại", "sđt", "là ai", "là gì", "là sao", "cái gì", "như thế nào",
            "tại sao", "vì sao", "không hiểu", "chưa hiểu", "xem lại", "kiểm tra",
        )
        return any(m in low for m in non_addr_markers)

    async def _handle_data_collection(
        self,
        session_id: str,
        user_message: str,
        order_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        current_step = self._get_next_missing_step(order_data)

        # Extract info from message (skip LLM guessing during explicit contact steps so exact user-typed name & phone are preserved)
        if current_step not in ("sender_contact", "receiver_contact"):
            extracted = await self.llm.extract_order_info(user_message, order_data)
            order_data.update(extracted)
        if order_data.get("sender_name"):
            cleaned_sn = re.sub(r"(?<!\d)0\d{8,10}(?!\d)", "", str(order_data["sender_name"])).strip(" ,.-:;_/")
            if cleaned_sn:
                order_data["sender_name"] = cleaned_sn

        # Fallback slot filling for the current question if not extracted by rules
        clean_msg = user_message.strip()
        if clean_msg:
            if current_step == "pickup_address" and not order_data.get("pickup_address"):
                if self._is_non_address_query(clean_msg):
                    q_text, q_replies = STEP_QUESTIONS["pickup_address"]
                    return {
                        "messages": [
                            f"Dạ em đang hỗ trợ anh/chị tạo đơn giao hàng ạ. {q_text}",
                        ],
                        "quick_replies": q_replies + ["Hủy đặt đơn"],
                        "card": None,
                        "new_state": "THU_THAP_THONG_TIN",
                        "order_data": order_data,
                    }
                addr_cand = re.sub(
                    r"^(?:dạ\s+)?(?:tôi|mình|em|anh|chị)?\s*(?:muốn|cần)?\s*(?:gửi hàng|tạo đơn(?:\s+giao hàng)?|đặt đơn(?:\s+giao hàng)?|ship hàng)\s*(?:ở|tại|từ)?\s*",
                    "",
                    clean_msg,
                    flags=re.IGNORECASE,
                ).strip(" ,.-:!?")
                if addr_cand:
                    order_data["pickup_address"] = addr_cand
            elif current_step == "delivery_address" and not order_data.get("delivery_address"):
                if self._is_non_address_query(clean_msg):
                    q_text, q_replies = STEP_QUESTIONS["delivery_address"]
                    return {
                        "messages": [
                            f"Dạ nội dung vừa rồi chưa phải địa chỉ giao hàng ạ. {q_text}",
                        ],
                        "quick_replies": q_replies + ["Hủy đặt đơn"],
                        "card": None,
                        "new_state": "THU_THAP_THONG_TIN",
                        "order_data": order_data,
                    }
                order_data["delivery_address"] = clean_msg
            elif current_step == "item_type" and not order_data.get("item_type"):
                order_data["item_type"] = clean_msg
            elif current_step == "service_type" and not order_data.get("service_type"):
                if "hỏa tốc" in clean_msg.lower():
                    order_data["service_type"] = "hoa_toc"
                elif "nhanh" in clean_msg.lower():
                    order_data["service_type"] = "nhanh"
                else:
                    order_data["service_type"] = "tieu_chuan"
            elif current_step == "cod_amount" and order_data.get("cod_amount") is None:
                if re.search(r"\b(?:không|ko|khong)\b|^(?:0|0\s*đ|0\s*vnd)$", clean_msg.lower()):
                    order_data["cod_amount"] = 0.0

        # Handle sender_contact step explicitly
        if current_step == "sender_contact" and clean_msg:
            if not order_data.get("sender_phone"):
                s_phone = extract_phone_number(user_message)
                if s_phone:
                    order_data["sender_phone"] = s_phone
                elif re.search(r"\d{5,}", user_message):
                    return {
                        "messages": [
                            "Số điện thoại người gửi chưa đúng định dạng ạ (cần 10 chữ số, ví dụ 0901234567). Anh/chị nhập lại giúp em nhé! 🙏"
                        ],
                        "quick_replies": [],
                        "card": None,
                        "new_state": "THU_THAP_THONG_TIN",
                        "order_data": order_data,
                    }

            if order_data.get("sender_phone") and not _validate_vn_phone(order_data["sender_phone"]):
                order_data["sender_phone"] = None
                return {
                    "messages": [
                        "Số điện thoại người gửi chưa đúng định dạng ạ (cần 10 chữ số, ví dụ 0901234567). Anh/chị nhập lại giúp em nhé! 🙏"
                    ],
                    "quick_replies": [],
                    "card": None,
                    "new_state": "THU_THAP_THONG_TIN",
                    "order_data": order_data,
                }

            if not order_data.get("sender_name"):
                raw_name = re.sub(r"(?<!\d)0[\d\s._-]{8,13}\d(?!\d)", " ", user_message)
                if order_data.get("sender_phone"):
                    raw_name = raw_name.replace(order_data["sender_phone"], " ")
                raw_name = re.sub(
                    r"(?:họ\s*(?:và\s*)?tên|người\s*gửi|người\s*đặt|người\s*tạo(?:\s*đơn)?|tên|sđt|số\s*điện\s*thoại|điện\s*thoại|tôi\s*là|mình\s*là)[:\s_-]*",
                    " ",
                    raw_name,
                    flags=re.IGNORECASE,
                )
                raw_name = re.sub(r"\s+", " ", raw_name).strip(" ,.-:;_/")
                if raw_name and len(raw_name) <= 40 and not self._is_non_address_query(raw_name):
                    order_data["sender_name"] = raw_name
                elif order_data.get("sender_phone"):
                    order_data["sender_name"] = "Khách gửi"

            if order_data.get("sender_name") and not order_data.get("sender_phone"):
                return {
                    "messages": [
                        f"Dạ em đã ghi nhận tên người gửi là **{order_data['sender_name']}** ạ. Anh/chị cho em xin **số điện thoại người gửi** (10 chữ số) nữa nhé! 📱"
                    ],
                    "quick_replies": [],
                    "card": None,
                    "new_state": "THU_THAP_THONG_TIN",
                    "order_data": order_data,
                }

        # If current step is receiver_contact (or contact missing), parse receiver name and phone
        if current_step != "sender_contact":
            if not order_data.get("receiver_phone"):
                phone = extract_phone_number(user_message)
                if phone:
                    order_data["receiver_phone"] = phone

            if order_data.get("receiver_phone") and not _validate_vn_phone(order_data["receiver_phone"]):
                return {
                    "messages": [
                        "Số điện thoại người nhận chưa đúng định dạng ạ (cần 10 chữ số, ví dụ 0901234567). Anh/chị nhập lại giúp em nhé! 🙏"
                    ],
                    "quick_replies": [],
                    "card": None,
                    "new_state": "THU_THAP_THONG_TIN",
                    "order_data": order_data,
                }

            if not order_data.get("receiver_name") and order_data.get("receiver_phone"):
                cleaned_text = re.sub(r"(?<!\d)0[\d\s._-]{8,13}\d(?!\d)", " ", user_message)
                cleaned_text = cleaned_text.replace(order_data["receiver_phone"], " ")
                cleaned_text = re.sub(
                    r"(?:họ\s*(?:và\s*)?tên|người\s*nhận|tên|sđt|số\s*điện\s*thoại|điện\s*thoại)[:\s_-]*",
                    " ",
                    cleaned_text,
                    flags=re.IGNORECASE,
                )
                cleaned_text = re.sub(r"\s+", " ", cleaned_text).strip(" ,.-:;_/")
                if cleaned_text and len(cleaned_text) <= 40:
                    order_data["receiver_name"] = cleaned_text
                else:
                    order_data["receiver_name"] = "Khách nhận"

        # Check next step
        next_step = self._get_next_missing_step(order_data)

        # Still missing some fields -> ask next field
        if next_step:
            q_text, q_replies = STEP_QUESTIONS[next_step]
            return {
                "messages": [q_text],
                "quick_replies": q_replies,
                "card": None,
                "new_state": "THU_THAP_THONG_TIN",
                "order_data": order_data,
            }

        # All fields collected -> Calculate quote and transition to BAO_GIA
        try:
            quote = await tinh_phi_ship(
                tinh_di=order_data["pickup_address"],
                tinh_den=order_data["delivery_address"],
                can_nang_kg=float(order_data["weight_kg"]),
                dich_vu=order_data.get("service_type", "tieu_chuan"),
                bao_hiem=bool(order_data.get("needs_insurance", False)),
                cod_amount=float(order_data.get("cod_amount", 0)),
            )
            order_data["quote"] = quote

            quote_card = {
                "type": "quote",
                "pickup": order_data["pickup_address"],
                "delivery": order_data["delivery_address"],
                "service_name": quote["dich_vu_name"],
                "weight": f"{order_data['weight_kg']} kg",
                "shipping_fee": quote["shipping_fee"],
                "insurance_fee": quote["insurance_fee"],
                "cod_fee": quote["cod_fee"],
                "total_fee": quote["total_fee"],
                "delivery_time": quote["delivery_time"],
            }

            return {
                "messages": [
                    "Em đã tính xong phí giao hàng cho kiện của anh/chị rồi ạ! 📋",
                    f"Tổng cước vận chuyển là **{quote['total_fee']:,}đ**, thời gian giao dự kiến: **{quote['delivery_time']}**.",
                ],
                "quick_replies": ["Xác nhận thông tin", "Đổi dịch vụ khác", "Hủy đặt đơn"],
                "card": quote_card,
                "new_state": "BAO_GIA",
                "order_data": order_data,
            }
        except ValueError as e:
            return {
                "messages": [f"Dạ có vấn đề về thông tin đơn hàng: {str(e)}", "Anh/chị vui lòng điều chỉnh lại giúp em nhé!"],
                "quick_replies": ["Đổi gói Tiêu chuẩn", "Đổi gói Nhanh", "Hủy đặt đơn"],
                "card": None,
                "new_state": "THU_THAP_THONG_TIN",
                "order_data": order_data,
            }

    async def _handle_quote_review(
        self,
        session_id: str,
        user_message: str,
        order_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        msg_lower = user_message.lower()

        # Service change
        if "đổi dịch vụ" in msg_lower or "gói khác" in msg_lower:
            return {
                "messages": ["Anh/chị muốn chuyển sang gói dịch vụ nào ạ?"],
                "quick_replies": ["Tiêu chuẩn", "Giao nhanh", "Hỏa tốc"],
                "card": None,
                "new_state": "THU_THAP_THONG_TIN",
                "order_data": {**order_data, "service_type": None},
            }

        if any(w in msg_lower for w in ["tiêu chuẩn", "nhanh", "hỏa tốc"]):
            extracted = await self.llm.extract_order_info(user_message, order_data)
            order_data.update(extracted)
            return await self._handle_data_collection(session_id, "", order_data)

        # Move to XAC_NHAN
        if any(w in msg_lower for w in ["xác nhận", "ok", "đồng ý", "tiếp tục", "được"]):
            quote = order_data.get("quote", {})
            summary_card = {
                "type": "order_summary",
                "pickup_address": order_data["pickup_address"],
                "delivery_address": order_data["delivery_address"],
                "sender_name": order_data.get("sender_name", "Khách gửi"),
                "sender_phone": mask_phone(order_data.get("sender_phone", "")),
                "receiver_name": order_data.get("receiver_name", "Khách nhận"),
                "receiver_phone": mask_phone(order_data.get("receiver_phone", "")),
                "item_type": order_data.get("item_type", ""),
                "weight_kg": order_data.get("weight_kg", 1.0),
                "service_name": quote.get("dich_vu_name", "Tiêu chuẩn"),
                "cod_amount": order_data.get("cod_amount", 0),
                "total_fee": quote.get("total_fee", 0),
            }

            return {
                "messages": [
                    "Anh/chị kiểm tra lại toàn bộ thông tin đơn hàng bên dưới giúp em nhé! 📝",
                    "Nếu mọi thứ đã chính xác, anh/chị bấm **Xác nhận đặt đơn** để chọn phương thức thanh toán nhé ạ.",
                ],
                "quick_replies": ["Xác nhận đặt đơn", "Sửa người gửi", "Sửa người nhận", "Sửa địa chỉ", "Hủy đặt đơn"],
                "card": summary_card,
                "new_state": "XAC_NHAN",
                "order_data": order_data,
            }

        return {
            "messages": ["Anh/chị muốn xác nhận mức báo giá này hay muốn đổi dịch vụ khác ạ?"],
            "quick_replies": ["Xác nhận thông tin", "Đổi dịch vụ khác", "Hủy đặt đơn"],
            "card": None,
            "new_state": "BAO_GIA",
            "order_data": order_data,
        }

    async def _handle_confirmation(
        self,
        session_id: str,
        user_message: str,
        order_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        msg_lower = user_message.lower()

        if "sửa" in msg_lower:
            if "địa chỉ" in msg_lower:
                order_data["pickup_address"] = None
                order_data["delivery_address"] = None
            elif "người gửi" in msg_lower or "người đặt" in msg_lower:
                order_data["sender_name"] = None
                order_data["sender_phone"] = None
            elif "người nhận" in msg_lower or "sđt" in msg_lower:
                order_data["receiver_name"] = None
                order_data["receiver_phone"] = None
            return {
                "messages": ["Dạ, anh/chị nhập lại thông tin cần sửa giúp em nhé!"],
                "quick_replies": [],
                "card": None,
                "new_state": "THU_THAP_THONG_TIN",
                "order_data": order_data,
            }

        # Explicit confirmation
        if any(w in msg_lower for w in ["xác nhận đặt đơn", "xác nhận", "đặt luôn", "tạo đơn"]):
            payment_card = {
                "type": "payment_selection",
                "total_fee": order_data.get("quote", {}).get("total_fee", 0),
                "options": [
                    {"id": "cod", "title": "Tiền mặt cho shipper (COD)", "desc": "Thanh toán khi nhận hàng"},
                    {"id": "vietqr", "title": "Chuyển khoản VietQR", "desc": "Quét mã QR qua app ngân hàng"},
                    {"id": "vi_dien_tu", "title": "Ví điện tử", "desc": "Momo, ZaloPay (giả lập)"},
                ],
            }

            return {
                "messages": [
                    "Dạ tuyệt vời! Đơn hàng đã sẵn sàng được tạo. 🎉",
                    "Anh/chị vui lòng chọn hình thức thanh toán cước phí bên dưới giúp em nhé (Hiệu lực trong 15 phút):",
                ],
                "quick_replies": ["Tiền mặt (COD)", "Chuyển khoản VietQR", "Ví điện tử"],
                "card": payment_card,
                "new_state": "THANH_TOAN",
                "order_data": order_data,
            }

        return {
            "messages": ["Anh/chị bấm 'Xác nhận đặt đơn' để hoàn tất nhé, hoặc bấm 'Sửa thông tin' nếu cần chỉnh sửa."],
            "quick_replies": ["Xác nhận đặt đơn", "Sửa địa chỉ", "Hủy đặt đơn"],
            "card": None,
            "new_state": "XAC_NHAN",
            "order_data": order_data,
        }

    async def _handle_payment(
        self,
        session_id: str,
        user_message: str,
        order_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        msg_lower = user_message.lower()

        # User confirms payment or chose COD / E-wallet
        is_question = "?" in msg_lower or "chưa" in msg_lower
        is_paid = not is_question and any(
            p in msg_lower
            for p in [
                "tôi đã chuyển khoản",
                "đã chuyển",
                "chuyển rồi",
                "chuyển khoản rồi",
                "chuyển xong",
                "đã thanh toán",
                "thanh toán rồi",
                "thanh toán xong",
                "xác nhận chuyển khoản",
            ]
        )
        is_cash = "tiền mặt" in msg_lower or "cod" in msg_lower
        is_wallet = "ví điện tử" in msg_lower or "momo" in msg_lower or "zalopay" in msg_lower

        # Handle VietQR selection only for an explicit method choice, not when the user is
        # already confirming a payment that has been shown in the QR screen.
        if not (is_paid or is_cash or is_wallet) and ("vietqr" in msg_lower or "chuyển khoản" in msg_lower or "qr" in msg_lower):
            total_fee = order_data.get("quote", {}).get("total_fee", 30000)
            pay_info = await tao_thanh_toan("MOCK-TEMP", "vietqr", total_fee)
            order_data["payment_method"] = "vietqr"
            order_data["payment_tx"] = pay_info["transaction_code"]

            qr_card = {
                "type": "qr_payment",
                "qr_url": pay_info["qr_data"],
                "amount": total_fee,
                "account_name": "CONG TY GIAO HANG MAI",
                "account_no": "0988889999",
                "bank": "MB Bank",
                "content": f"THANHTOAN {session_id[:8]}",
                "expires_in": "15 phút",
            }

            return {
                "messages": [
                    f"Anh/chị quét mã QR bên dưới để thanh toán cước phí **{total_fee:,}đ** nhé!",
                    "Sau khi chuyển xong, anh/chị bấm nút **'Tôi đã chuyển khoản'** để hoàn tất đặt đơn ạ.",
                ],
                "quick_replies": ["Tôi đã chuyển khoản", "Đổi sang Tiền mặt (COD)"],
                "card": qr_card,
                "new_state": "THANH_TOAN",
                "order_data": order_data,
            }

        if is_paid or is_cash or is_wallet:
            method = "cod" if is_cash else ("vietqr" if is_paid else "vi_dien_tu")

            # Create final order in DB!
            try:
                order_result = await tao_don_hang(
                    session_id=session_id,
                    sender_name=order_data.get("sender_name", "Khách gửi"),
                    sender_phone=order_data.get("sender_phone", order_data.get("receiver_phone", "0901234567")),
                    pickup_address=order_data["pickup_address"],
                    delivery_address=order_data["delivery_address"],
                    receiver_name=order_data["receiver_name"],
                    receiver_phone=order_data["receiver_phone"],
                    item_type=order_data["item_type"],
                    weight_kg=float(order_data["weight_kg"]),
                    service_type=order_data.get("service_type", "tieu_chuan"),
                    needs_insurance=bool(order_data.get("needs_insurance", False)),
                    cod_amount=float(order_data.get("cod_amount", 0)),
                    payment_method=method,
                )

                tx_code = order_data.get("payment_tx")
                if method == "vietqr":
                    if not tx_code:
                        pay_info = await tao_thanh_toan(
                            order_result["order_code"], "vietqr", order_result["total_fee"]
                        )
                        tx_code = pay_info["transaction_code"]
                    await kiem_tra_thanh_toan(tx_code, order_code=order_result["order_code"])
                elif method == "vi_dien_tu":
                    pay_info = await tao_thanh_toan(
                        order_result["order_code"], "vi_dien_tu", order_result["total_fee"]
                    )
                    tx_code = pay_info["transaction_code"]
                    await kiem_tra_thanh_toan(tx_code, order_code=order_result["order_code"])
                else:
                    tx_code = None

                payment_status = "da_thanh_toan" if method in ("vietqr", "vi_dien_tu") else "chua_thanh_toan"

                tracking_card = {
                    "type": "order_success",
                    "order_code": order_result["order_code"],
                    "status_display": "Chờ lấy hàng",
                    "sender_name": order_data.get("sender_name", "Khách gửi"),
                    "sender_phone": mask_phone(order_data.get("sender_phone", "")),
                    "receiver_name": order_result["receiver_name"],
                    "receiver_phone": order_result["receiver_phone"],
                    "pickup_address": order_result["pickup_address"],
                    "delivery_address": order_result["delivery_address"],
                    "item_type": order_result["item_type"],
                    "weight_kg": float(order_data["weight_kg"]),
                    "service_name": order_result["service_name"],
                    "cod_amount": float(order_data.get("cod_amount", 0)),
                    "total_fee": order_result["total_fee"],
                    "delivery_time": order_result["delivery_time"],
                    "payment_method": method,
                    "payment_status": payment_status,
                    "payment_tx": tx_code,
                }

                if method == "vietqr":
                    pay_confirm_line = (
                        f"✅ Hệ thống **đã ghi nhận thanh toán chuyển khoản VietQR ({order_result['total_fee']:,}đ)** "
                        f"cho mã vận đơn **{order_result['order_code']}**.\n"
                    )
                elif method == "vi_dien_tu":
                    pay_confirm_line = (
                        f"✅ Hệ thống **đã ghi nhận thanh toán Ví điện tử ({order_result['total_fee']:,}đ)** "
                        f"cho mã vận đơn **{order_result['order_code']}**.\n"
                    )
                else:
                    pay_confirm_line = (
                        f"Mã vận đơn của anh/chị là: **{order_result['order_code']}** "
                        f"(Thanh toán tiền mặt **{order_result['total_fee']:,}đ** khi gửi/nhận).\n"
                    )

                return {
                    "messages": [
                        "🎉 **Chúc mừng anh/chị! Đơn hàng đã được tạo thành công!**",
                        f"{pay_confirm_line}Shipper sẽ liên hệ lấy hàng trong vòng 30-60 phút. Cảm ơn anh/chị đã tin tưởng dịch vụ! ❤️",
                    ],
                    "quick_replies": ["Theo dõi đơn hàng", "Tôi đã thanh toán chưa?", "Tạo đơn mới"],
                    "card": tracking_card,
                    "new_state": "HOAN_TAT",
                    "order_data": {},
                }
            except Exception as e:
                logger.error(f"Error creating order: {e}")
                return {
                    "messages": [f"Có lỗi khi lưu đơn hàng: {str(e)}. Anh/chị vui lòng thử lại giúp em nhé!"],
                    "quick_replies": ["Thử lại", "Gặp nhân viên"],
                    "card": None,
                    "new_state": "THANH_TOAN",
                    "order_data": order_data,
                }

        return {
            "messages": ["Anh/chị vui lòng chọn phương thức thanh toán để em hoàn tất đơn nhé ạ!"],
            "quick_replies": ["Tiền mặt (COD)", "Chuyển khoản VietQR", "Ví điện tử"],
            "card": None,
            "new_state": "THANH_TOAN",
            "order_data": order_data,
        }
