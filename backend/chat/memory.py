"""Conversation Memory and Deep Context Management for Mai RAG Chatbot."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from .preprocessor import extract_order_code, extract_phone_number, mask_phone

SERVICE_LABELS = {
    "tieu_chuan": "Tiêu chuẩn",
    "nhanh": "Giao nhanh",
    "hoa_toc": "Hỏa tốc",
}

PAYMENT_LABELS = {
    "cod": "Tiền mặt (COD)",
    "vietqr": "Chuyển khoản VietQR",
    "vi_dien_tu": "Ví điện tử",
}


def _extract_ticket_code(text: str) -> Optional[str]:
    match = re.search(r"TK-\d{6}-\d{4}", text.upper().replace(" ", ""))
    return match.group() if match else None


def _summarize_reply(text: str, max_len: int = 110) -> str:
    clean = re.sub(r"\s+", " ", (text or "").replace("**", "")).strip()
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


class ConversationMemory:
    """Extracts, persists, and recalls rich multi-turn context from history + DB orders."""

    AUTO_GREETINGS = {"xin chào", "chào", "hi", "hello", "bắt đầu", "start"}

    @staticmethod
    def extract_context_from_history(
        messages: List[Dict[str, Any]],
        order_data: Optional[Dict[str, Any]] = None,
        db_orders: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Analyze all past turns, active order_data, and persisted DB orders to extract:
        - customer_name, customer_phone
        - order_codes, ticket_codes
        - orders_created (all full order dicts from DB / cards)
        - last_order (complete order dict including item_type, weight_kg, addresses, receiver, fees)
        - last_quote (latest shipping quote)
        - user_questions, substantive_questions, qa_pairs
        - last_rag_category
        """
        context: Dict[str, Any] = {
            "customer_name": None,
            "customer_phone": None,
            "order_codes": [],
            "ticket_codes": [],
            "pickup_address": None,
            "delivery_address": None,
            "item_type": None,
            "weight_kg": None,
            "user_questions": [],
            "substantive_questions": [],
            "qa_pairs": [],
            "recent_turns": [],
            "orders_created": [],
            "last_order": None,
            "last_quote": None,
            "last_rag_category": None,
        }

        pending_q: Optional[Dict[str, Any]] = None

        for idx, msg in enumerate(messages or []):
            role = msg.get("role", "")
            text = (msg.get("content") or "").strip()
            meta = msg.get("metadata") or msg.get("metadata_json") or {}
            card = msg.get("card") or meta.get("card")
            rag_sources = msg.get("rag_sources") or meta.get("rag_sources") or []

            if not text and not card:
                continue

            if role == "user":
                context["user_questions"].append(text)
                if text.lower().strip("!.,? ") not in ConversationMemory.AUTO_GREETINGS:
                    context["substantive_questions"].append(text)
                    pending_q = {
                        "index": len(context["substantive_questions"]),
                        "msg_id": msg.get("id", idx),
                        "question": text,
                        "timestamp": msg.get("timestamp"),
                        "answer_summary": "",
                        "sources": [],
                    }
                    context["qa_pairs"].append(pending_q)
                else:
                    pending_q = None

                phone = extract_phone_number(text)
                if phone and not context["customer_phone"]:
                    context["customer_phone"] = phone

                code = extract_order_code(text)
                if code and code not in context["order_codes"]:
                    context["order_codes"].append(code)

                t_code = _extract_ticket_code(text)
                if t_code and t_code not in context["ticket_codes"]:
                    context["ticket_codes"].append(t_code)

                name_match = re.search(
                    r"(?:tên tôi là|tên mình là|tôi tên là|mình tên là|tôi tên|mình tên|tôi là|mình là|em tên là|em là|anh là|chị là)\s+([A-ZÀ-Ỹa-zà-ỹ]+(?:\s+[A-ZÀ-Ỹa-zà-ỹ]+){0,3})",
                    text,
                    re.IGNORECASE,
                )
                if name_match and not context["customer_name"]:
                    candidate = name_match.group(1).strip()
                    if candidate.lower().startswith("là "):
                        candidate = candidate[3:].strip()
                    stop_words = {
                        "muốn", "cần", "người", "khách", "gửi", "đặt", "hỏi",
                        "bị", "ở", "giao", "ship", "ai", "gì", "sao", "khách hàng", "nãy",
                    }
                    cand_words = candidate.lower().split()
                    filtered = []
                    for w in cand_words:
                        if w in stop_words:
                            break
                        filtered.append(w)
                    if filtered:
                        context["customer_name"] = " ".join(filtered).title()

            elif role == "assistant":
                if pending_q is not None and text and not pending_q["answer_summary"]:
                    pending_q["answer_summary"] = _summarize_reply(text)
                if pending_q is not None and rag_sources:
                    pending_q["sources"] = [s.get("title", "") for s in rag_sources[:2]]

                if rag_sources:
                    cat_raw = meta.get("rag_category")
                    if cat_raw:
                        context["last_rag_category"] = cat_raw

                code = extract_order_code(text)
                if code and code not in context["order_codes"]:
                    context["order_codes"].append(code)

                t_code = _extract_ticket_code(text)
                if t_code and t_code not in context["ticket_codes"]:
                    context["ticket_codes"].append(t_code)

                if isinstance(card, dict):
                    ctype = card.get("type")
                    c_code = card.get("order_code")
                    if c_code and c_code not in context["order_codes"]:
                        context["order_codes"].append(c_code)

                    if ctype == "quote":
                        context["last_quote"] = {
                            "pickup": card.get("pickup"),
                            "delivery": card.get("delivery"),
                            "weight": card.get("weight"),
                            "service_name": card.get("service_name"),
                            "shipping_fee": card.get("shipping_fee"),
                            "total_fee": card.get("total_fee"),
                            "delivery_time": card.get("delivery_time"),
                        }
                        context["pickup_address"] = card.get("pickup") or context["pickup_address"]
                        context["delivery_address"] = card.get("delivery") or context["delivery_address"]

                    elif ctype in ("order_success", "tracking", "order_summary"):
                        existing = dict(context["last_order"] or {})
                        fee_val = card.get("total_fee")
                        fee_str = f"{int(fee_val):,}đ" if fee_val is not None else existing.get("shipping_fee")
                        pay_m_raw = card.get("payment_method") or existing.get("payment_method")
                        pay_s_raw = card.get("payment_status") or existing.get("payment_status")
                        if not pay_s_raw and pay_m_raw in ("vietqr", "vi_dien_tu"):
                            pay_s_raw = "da_thanh_toan"
                        merged_order = {
                            "order_code": c_code or existing.get("order_code"),
                            "sender_name": card.get("sender_name") or existing.get("sender_name"),
                            "sender_phone": card.get("sender_phone") or existing.get("sender_phone"),
                            "receiver_name": card.get("receiver_name") or existing.get("receiver_name"),
                            "receiver_phone": card.get("receiver_phone") or existing.get("receiver_phone"),
                            "pickup_address": card.get("pickup_address") or card.get("pickup") or existing.get("pickup_address"),
                            "delivery_address": card.get("delivery_address") or card.get("delivery") or existing.get("delivery_address"),
                            "item_type": card.get("item_type") or existing.get("item_type"),
                            "weight_kg": card.get("weight_kg") if card.get("weight_kg") is not None else existing.get("weight_kg"),
                            "cod_amount": card.get("cod_amount") if card.get("cod_amount") is not None else existing.get("cod_amount"),
                            "shipping_fee": fee_str,
                            "total_fee": fee_val if fee_val is not None else existing.get("total_fee"),
                            "service_type": card.get("service_name") or existing.get("service_type"),
                            "payment_method": PAYMENT_LABELS.get(pay_m_raw, pay_m_raw),
                            "payment_method_raw": pay_m_raw,
                            "payment_status": pay_s_raw,
                            "payment_tx": card.get("payment_tx") or existing.get("payment_tx"),
                            "estimated_days": card.get("delivery_time") or existing.get("estimated_days"),
                            "status_display": card.get("status_display") or existing.get("status_display"),
                        }
                        context["last_order"] = merged_order
                        if merged_order.get("item_type"):
                            context["item_type"] = merged_order["item_type"]
                        if merged_order.get("weight_kg") is not None:
                            context["weight_kg"] = merged_order["weight_kg"]
                        if merged_order.get("pickup_address"):
                            context["pickup_address"] = merged_order["pickup_address"]
                        if merged_order.get("delivery_address"):
                            context["delivery_address"] = merged_order["delivery_address"]

                # Fallback text parsing when cards were not stored in older sessions
                if code and any(
                    kw in text.lower()
                    for kw in ("đặt đơn thành công", "tạo thành công", "mã vận đơn", "cước phí")
                ):
                    order_info = dict(context["last_order"] or {"order_code": code})
                    order_info["order_code"] = code
                    recv_match = re.search(r"người nhận[:\s]+([^\n,•]+)", text, re.IGNORECASE)
                    if recv_match and not order_info.get("receiver_name"):
                        order_info["receiver_name"] = recv_match.group(1).strip()
                    fee_match = re.search(
                        r"(?:cước phí|phí ship|tổng cước|cước)[:\s]+([\d.,]+\s*(?:đ|đồng|vnđ|k)?)",
                        text,
                        re.IGNORECASE,
                    )
                    if fee_match and not order_info.get("shipping_fee"):
                        order_info["shipping_fee"] = fee_match.group(1).strip()
                    addr_match = re.search(
                        r"(?:giao đến|địa chỉ giao|giao tới)[:\s]+([^\n•]+)", text, re.IGNORECASE
                    )
                    if addr_match and not order_info.get("delivery_address"):
                        order_info["delivery_address"] = addr_match.group(1).strip()
                    context["last_order"] = order_info

        # Ground-truth enrichment from actual SQLite `orders` rows in this session!
        if db_orders:
            context["orders_created"] = db_orders
            latest_db_order = db_orders[-1]
            ocode = latest_db_order.get("order_code")
            if ocode and ocode not in context["order_codes"]:
                context["order_codes"].append(ocode)
            existing = dict(context["last_order"] or {})
            svc_raw = latest_db_order.get("service_type", "")
            pay_raw = latest_db_order.get("payment_method", "")
            pay_label = PAYMENT_LABELS.get(pay_raw, pay_raw or existing.get("payment_method") or "Tiền mặt (COD)")
            pay_status = latest_db_order.get("payment_status") or (
                "da_thanh_toan" if pay_raw in ("vietqr", "vi_dien_tu") else "chua_thanh_toan"
            )
            pay_status_display = (
                f"Đã thanh toán thành công ({pay_label})"
                if pay_status == "da_thanh_toan"
                else "Chưa thanh toán trước – Thanh toán tiền mặt (COD) cho shipper"
            )
            tot_fee = latest_db_order.get("total_fee")
            context["last_order"] = {
                **existing,
                "order_code": ocode,
                "sender_name": latest_db_order.get("sender_name"),
                "sender_phone": mask_phone(latest_db_order.get("sender_phone", "")) if latest_db_order.get("sender_phone") else existing.get("sender_phone"),
                "receiver_name": latest_db_order.get("receiver_name"),
                "receiver_phone": mask_phone(latest_db_order.get("receiver_phone", "")),
                "pickup_address": latest_db_order.get("pickup_address"),
                "delivery_address": latest_db_order.get("delivery_address"),
                "item_type": latest_db_order.get("item_type"),
                "weight_kg": latest_db_order.get("weight_kg"),
                "service_type": SERVICE_LABELS.get(svc_raw, svc_raw or existing.get("service_type")),
                "cod_amount": latest_db_order.get("cod_amount", 0),
                "total_fee": tot_fee,
                "shipping_fee": f"{int(tot_fee):,}đ" if tot_fee is not None else existing.get("shipping_fee"),
                "payment_method": pay_label,
                "payment_method_raw": pay_raw,
                "payment_status": pay_status,
                "payment_status_display": pay_status_display,
                "payment_tx": latest_db_order.get("payment_tx") or existing.get("payment_tx"),
                "status_display": latest_db_order.get("status_display") or existing.get("status_display") or "Chờ lấy hàng",
            }
            context["item_type"] = latest_db_order.get("item_type") or context["item_type"]
            context["weight_kg"] = latest_db_order.get("weight_kg") or context["weight_kg"]
            context["pickup_address"] = latest_db_order.get("pickup_address") or context["pickup_address"]
            context["delivery_address"] = latest_db_order.get("delivery_address") or context["delivery_address"]

        # Enrich with in-flight order_data if user is mid-order or just finished collecting
        if order_data:
            if order_data.get("pickup_address"):
                context["pickup_address"] = order_data["pickup_address"]
            if order_data.get("delivery_address"):
                context["delivery_address"] = order_data["delivery_address"]
            if order_data.get("item_type"):
                context["item_type"] = order_data["item_type"]
            if order_data.get("weight_kg") is not None:
                context["weight_kg"] = order_data["weight_kg"]
            if order_data.get("sender_name") and not context["customer_name"]:
                context["customer_name"] = order_data["sender_name"]
            if order_data.get("sender_phone") and not context["customer_phone"]:
                context["customer_phone"] = order_data["sender_phone"]
            if order_data.get("quote") and not context["last_quote"]:
                q = order_data["quote"]
                context["last_quote"] = {
                    "pickup": order_data.get("pickup_address"),
                    "delivery": order_data.get("delivery_address"),
                    "weight": f"{order_data.get('weight_kg', 1)} kg",
                    "service_name": q.get("dich_vu_name"),
                    "shipping_fee": q.get("shipping_fee"),
                    "total_fee": q.get("total_fee"),
                    "delivery_time": q.get("delivery_time"),
                }

        context["recent_turns"] = messages[-12:] if messages else []
        return context

    @staticmethod
    def build_memory_summary(
        context: Dict[str, Any],
        current_state: str = "IDLE",
        order_data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        phone = context.get("customer_phone")
        return {
            "customer_name": context.get("customer_name"),
            "customer_phone_masked": mask_phone(phone) if phone else None,
            "current_state": current_state,
            "pickup_address": (order_data or {}).get("pickup_address") or context.get("pickup_address"),
            "delivery_address": (order_data or {}).get("delivery_address") or context.get("delivery_address"),
            "item_type": (order_data or {}).get("item_type") or context.get("item_type"),
            "order_codes": context.get("order_codes", []),
            "ticket_codes": context.get("ticket_codes", []),
            "last_order": context.get("last_order"),
            "last_quote": context.get("last_quote"),
            "question_count": len(context.get("substantive_questions", [])),
            "qa_pairs": context.get("qa_pairs", [])[-15:],
        }

    @staticmethod
    def is_memory_query(text: str) -> bool:
        """
        Detect ANY natural Vietnamese question asking the bot to remember/recall
        what was said, asked, quoted, or ordered earlier in the conversation.
        """
        text_lower = text.lower().strip()

        # 1. Explicit memory, payment-status & profile recall phrases
        faq_policy_exclusions = [
            "bằng cách nào", "những cách nào", "những hình thức nào", "hình thức nào",
            "phương thức nào", "bao lâu nhận được tiền", "tính sao", "tính như thế nào",
        ]
        if not any(ex in text_lower for ex in faq_policy_exclusions):
            payment_status_patterns = [
                "thanh toán chưa",
                "chuyển khoản chưa",
                "trả tiền chưa",
                "ghi nhận thanh toán",
                "ghi nhận chuyển khoản",
                "hệ thống ghi nhận",
                "chưa có ghi nhận",
                "chưa ghi nhận",
                "kiểm tra thanh toán",
                "trạng thái thanh toán",
                "tiền ship trả chưa",
                "đã thanh toán rồi chưa",
                "tôi thanh toán chưa",
                "mình thanh toán chưa",
            ]
            if any(p in text_lower for p in payment_status_patterns):
                return True

            if any(p in text_lower for p in ["đã thanh toán", "đã chuyển khoản", "đã trả tiền"]) and any(
                q in text_lower for q in ["chưa", "không", "hả", "sao", "vậy", "nhỉ", "?"]
            ):
                return True

        explicit_patterns = [
            "tôi tên gì", "tên tôi là gì", "tên mình là gì", "mình tên gì",
            "nhớ tên tôi", "nhớ tên mình",
            "sđt của tôi", "sđt của mình", "số điện thoại của tôi", "số điện thoại của mình", "số của tôi là gì",
            "bạn có nhớ", "em có nhớ", "mai có nhớ", "nhớ tôi không", "nhớ mình không",
            "còn nhớ không", "nhớ gì không",
            "tóm tắt lại", "tóm tắt cuộc trò chuyện", "tóm tắt nội dung",
            "lịch sử câu hỏi", "lịch sử trò chuyện", "lịch sử chat",
            "tôi đã hỏi những gì", "mình đã hỏi những gì", "tôi đã hỏi gì", "mình đã hỏi gì",
            "hỏi bạn những gì", "hỏi em những gì", "câu đầu tiên tôi hỏi", "câu đầu tiên mình hỏi",
            "câu trước tôi hỏi", "câu vừa rồi", "liệt kê câu hỏi", "xem lại câu hỏi",
            "nhắc lại đơn", "nhắc lại thông tin", "nhắc lại câu", "nhắc lại những gì",
            "gửi hàng gì vậy", "gửi cái gì vậy", "tôi gửi hàng gì", "mình gửi hàng gì",
            "món hàng vừa gửi", "đơn vừa tạo", "đơn vừa đặt",
            "mã đơn của tôi", "mã đơn của mình", "tôi đã đặt đơn chưa", "mình đã đặt đơn chưa",
            "họ tên người đặt", "họ và tên người đặt", "tên người đặt", "người đặt là ai", "thông tin người đặt", "ai đặt đơn",
            "họ tên đặt đơn", "họ và tên đặt đơn", "tên đặt đơn", "thông tin đặt đơn", "sđt đặt đơn", "số điện thoại đặt đơn",
            "họ tên người tạo", "họ và tên người tạo", "tên người tạo", "người tạo đơn", "ai tạo đơn", "người tạo là ai",
            "họ tên tạo đơn", "họ và tên tạo đơn", "tên tạo đơn", "thông tin tạo đơn", "thông tin người tạo", "sđt tạo đơn", "số điện thoại tạo đơn",
            "chủ đơn", "chủ đơn hàng", "ai là người gửi", "ai là người đặt", "ai là người tạo", "ai gửi hàng",
            "họ tên người gửi", "họ và tên người gửi", "tên người gửi", "người gửi là ai", "thông tin người gửi", "sđt người gửi", "số điện thoại người gửi",
            "họ tên gửi hàng", "họ và tên gửi hàng", "tên gửi hàng",
            "họ tên người nhận", "họ và tên người nhận", "tên người nhận", "người nhận là ai", "thông tin người nhận", "sđt người nhận", "số điện thoại người nhận",
            "ai nhận hàng", "ai là người nhận",
            "thông tin đơn hàng", "chi tiết đơn hàng", "đơn hàng gửi là gì",
            "đơn giao là gì", "đơn gửi là gì", "đơn gửi là món gì", "đơn giao là món gì",
            "hàng gửi là gì", "hàng gửi là món gì", "gửi món gì", "món hàng là gì", "kiện hàng là gì",
            "đơn của tôi là gì", "đơn của mình là gì",
        ]
        if any(p in text_lower for p in explicit_patterns):
            return True

        # 1b. Pattern rule: asking WHO / NAME / PHONE / INFO of order creator / sender / receiver
        creator_party_query = bool(
            re.search(
                r"(?:họ\s*(?:và\s*)?tên|tên|ai|thông\s*tin|sđt|số\s*điện\s*thoại)\s*(?:của\s*)?(?:người\s*)?(?:tạo\s*đơn|đặt\s*đơn|gửi\s*hàng|gửi\s*đơn|nhận\s*hàng|nhận\s*đơn|chủ\s*đơn)",
                text_lower,
            )
        )
        if creator_party_query:
            return True

        # 2. General grammatical rule: Past temporal reference + Question / Recall word
        temporal_markers = [
            r"\bnãy\b",
            r"\blúc nãy\b",
            r"\bhồi nãy\b",
            r"\bban nãy\b",
            r"\bvừa rồi\b",
            r"\bvừa nãy\b",
            r"\bvừa mới\b",
            r"\bvừa tạo\b",
            r"\bvừa đặt\b",
            r"\bvừa gửi\b",
            r"\bvừa hỏi\b",
            r"\bvừa nói\b",
            r"\bmới tạo\b",
            r"\bmới đặt\b",
            r"\bmới gửi\b",
            r"\btrước đó\b",
            r"\btừ đầu giờ\b",
            r"\bnãy giờ\b",
            r"\bđã gửi\b",
            r"\bđã đặt\b",
            r"\bđã tạo\b",
            r"\bđã hỏi\b",
        ]
        has_temporal = any(re.search(pat, text_lower) for pat in temporal_markers)
        if has_temporal:
            question_or_recall_words = [
                "gì", "nào", "ai", "đâu", "bao nhiêu", "mấy", "sao", "thế nào",
                "nhỉ", "vậy", "thế", "hả", "chưa", "không", "nhớ", "nhắc", "?",
                "tên", "hàng", "đơn", "phí", "cước", "tiền", "sđt", "địa chỉ", "kg", "cân",
            ]
            # Exclude complaint statements like "hàng đã gửi bị vỡ rồi"
            complaint_words = ["bị vỡ", "bị hỏng", "lừa đảo", "chậm quá", "khiếu nại", "hủy đơn"]
            if any(q in text_lower for q in question_or_recall_words) and not any(
                c in text_lower for c in complaint_words
            ):
                return True

        return False

    @staticmethod
    def answer_memory_query(text: str, context: Dict[str, Any]) -> str:
        """Formulate a pinpoint, natural Vietnamese response recalling exact order, item, or chat history."""
        text_lower = text.lower().strip()
        user_questions = context.get("user_questions", [])
        substantive = context.get("substantive_questions", [])
        qa_pairs = context.get("qa_pairs", [])
        customer_name = context.get("customer_name")
        customer_phone = context.get("customer_phone")
        order_codes = context.get("order_codes", [])
        orders_created = context.get("orders_created", [])
        last_order = context.get("last_order")
        last_quote = context.get("last_quote")
        saved_item = context.get("item_type")
        saved_weight = context.get("weight_kg")

        # If user explicitly mentions an order code (e.g. GH-261202-5471), resolve that exact order first!
        asked_code = extract_order_code(text)
        if asked_code and orders_created:
            for db_o in reversed(orders_created):
                if db_o.get("order_code") == asked_code:
                    svc_r = db_o.get("service_type", "")
                    pay_r = db_o.get("payment_method", "")
                    pay_lbl = PAYMENT_LABELS.get(pay_r, pay_r or "Tiền mặt (COD)")
                    pay_st = db_o.get("payment_status") or ("da_thanh_toan" if pay_r in ("vietqr", "vi_dien_tu") else "chua_thanh_toan")
                    tot_f = db_o.get("total_fee")
                    last_order = {
                        "order_code": asked_code,
                        "sender_name": db_o.get("sender_name"),
                        "sender_phone": mask_phone(db_o.get("sender_phone", "")) if db_o.get("sender_phone") else None,
                        "receiver_name": db_o.get("receiver_name"),
                        "receiver_phone": mask_phone(db_o.get("receiver_phone", "")) if db_o.get("receiver_phone") else None,
                        "pickup_address": db_o.get("pickup_address"),
                        "delivery_address": db_o.get("delivery_address"),
                        "item_type": db_o.get("item_type"),
                        "weight_kg": db_o.get("weight_kg"),
                        "service_type": SERVICE_LABELS.get(svc_r, svc_r),
                        "cod_amount": db_o.get("cod_amount", 0),
                        "total_fee": tot_f,
                        "shipping_fee": f"{int(tot_f):,}đ" if tot_f is not None else None,
                        "payment_method": pay_lbl,
                        "payment_status": pay_st,
                    }
                    break

        name_prefix = f"anh/chị **{customer_name}**" if customer_name else "anh/chị"

        # ── 0. Hỏi cụ thể về TRẠNG THÁI THANH TOÁN / CHUYỂN KHOẢN ("và tôi đã thanh toán chưa", "ghi nhận chuyển khoản chưa") ──
        if any(w in text_lower for w in ["thanh toán", "chuyển khoản", "trả tiền", "ghi nhận"]):
            if last_order:
                o = last_order
                ocode = o.get("order_code", "")
                pay_method = o.get("payment_method") or "Tiền mặt (COD)"
                pay_status = o.get("payment_status")
                is_paid_done = pay_status == "da_thanh_toan" or any(
                    k in pay_method.lower() for k in ("vietqr", "chuyển khoản", "ví điện tử")
                )
                fee_str = o.get("shipping_fee") or (
                    f"{int(o['total_fee']):,}đ" if o.get("total_fee") is not None else "—"
                )
                cod_val = int(o.get("cod_amount") or 0)
                tx_str = f"\n• Mã giao dịch: **{o['payment_tx']}**" if o.get("payment_tx") else ""
                cod_note = (
                    f"\n• Tiền thu hộ COD người nhận: **{cod_val:,}đ** (sẽ đối soát hoàn trả cho người gửi sau khi giao thành công)"
                    if cod_val > 0
                    else ""
                )
                if is_paid_done:
                    return (
                        f"Dạ **hệ thống ĐÃ GHI NHẬN thanh toán thành công** cho đơn hàng **{ocode}** của {name_prefix} rồi ạ! ✅\n"
                        f"• Hình thức thanh toán: **{pay_method}**\n"
                        f"• Số tiền cước đã thanh toán: **{fee_str}**{tx_str}{cod_note}\n"
                        f"• Trạng thái vận đơn: **{o.get('status_display', 'Chờ lấy hàng')}** "
                        f"(Shipper sẽ đến lấy hàng và không thu lại cước phí này nữa ạ)."
                    )
                return (
                    f"Dạ đơn hàng **{ocode}** của {name_prefix} đang chọn hình thức **{pay_method}** nên **chưa thanh toán trước qua chuyển khoản** ạ. 💵\n"
                    f"• Cước vận chuyển cần thanh toán trực tiếp cho shipper: **{fee_str}**{cod_note}\n"
                    f"• Trạng thái vận đơn: **{o.get('status_display', 'Chờ lấy hàng')}**"
                )
            if context.get("current_state") == "THANH_TOAN":
                return (
                    "Dạ hiện đơn hàng đang ở bước chờ xác nhận thanh toán ạ. "
                    "Nếu anh/chị đã quét mã QR chuyển khoản xong, vui lòng bấm nút **'Tôi đã chuyển khoản'** "
                    "ngay bên dưới để hệ thống ghi nhận tức thì và cấp mã vận đơn nhé! 🙏"
                )
            return "Dạ hiện tại trong phiên này chưa có đơn hàng hoàn tất nào để kiểm tra thanh toán ạ. Anh/chị có muốn tạo đơn giao hàng mới không ạ?"

        # ── 1. Hỏi cụ thể về MẶT HÀNG / LOẠI HÀNG đã gửi ("tôi nãy gửi hàng gì vậy", "nãy gửi cái gì") ──
        if any(
            w in text_lower
            for w in ["hàng gì", "món gì", "cái gì", "loại hàng", "đồ gì", "kiện gì", "gửi gì"]
        ):
            item = (last_order or {}).get("item_type") or saved_item
            weight = (last_order or {}).get("weight_kg") if (last_order or {}).get("weight_kg") is not None else saved_weight
            if item:
                details = [f"Dạ lúc nãy {name_prefix} gửi mặt hàng **{item}**"]
                if weight is not None:
                    details[0] += f" (cân nặng **{weight:g} kg**)"
                details[0] += " ạ! 📦"
                if last_order:
                    if last_order.get("order_code"):
                        details.append(f"• Mã vận đơn: **{last_order['order_code']}**")
                    if last_order.get("pickup_address") and last_order.get("delivery_address"):
                        details.append(
                            f"• Hành trình: **{last_order['pickup_address']} → {last_order['delivery_address']}**"
                        )
                    if last_order.get("receiver_name"):
                        recv_ph = f" ({last_order['receiver_phone']})" if last_order.get("receiver_phone") else ""
                        details.append(f"• Người nhận: **{last_order['receiver_name']}**{recv_ph}")
                    if last_order.get("shipping_fee"):
                        details.append(f"• Tổng cước phí: **{last_order['shipping_fee']}**")
                return "\n".join(details)
            return "Dạ từ đầu cuộc trò chuyện đến giờ anh/chị chưa cung cấp thông tin loại hàng hóa nào ạ."

        # ── 2. Hỏi cụ thể về CÂN NẶNG ("nãy gửi mấy kg", "nặng bao nhiêu") ──
        if any(w in text_lower for w in ["mấy kg", "bao nhiêu kg", "mấy ký", "bao nhiêu cân", "nặng bao nhiêu", "khối lượng"]):
            weight = (last_order or {}).get("weight_kg") if (last_order or {}).get("weight_kg") is not None else saved_weight
            item = (last_order or {}).get("item_type") or saved_item
            if weight is not None:
                item_str = f" ({item})" if item else ""
                code_str = f" thuộc đơn **{last_order['order_code']}**" if last_order and last_order.get("order_code") else ""
                return f"Dạ kiện hàng{item_str} lúc nãy của {name_prefix}{code_str} có cân nặng là **{weight:g} kg** ạ! ⚖️"
            if last_quote and last_quote.get("weight"):
                return f"Dạ kiện hàng trong báo giá vừa rồi có cân nặng là **{last_quote['weight']}** ạ! ⚖️"
            return "Dạ trước đó anh/chị chưa nhập cân nặng của kiện hàng ạ."

        # ── 3a. Hỏi cụ thể về NGƯỜI GỬI / NGƯỜI ĐẶT / NGƯỜI TẠO ĐƠN ("họ tên tạo đơn", "thông tin người gửi") ──
        is_sender_creator_query = any(
            w in text_lower
            for w in [
                "người đặt", "người gửi", "người tạo", "chủ đơn",
                "ai tạo đơn", "ai đặt đơn", "ai gửi",
                "họ tên tạo đơn", "họ và tên tạo đơn", "tên tạo đơn", "thông tin tạo đơn", "sđt tạo đơn", "số điện thoại tạo đơn",
                "họ tên đặt đơn", "họ và tên đặt đơn", "tên đặt đơn", "thông tin đặt đơn", "sđt đặt đơn", "số điện thoại đặt đơn",
                "họ tên gửi hàng", "họ và tên gửi hàng", "tên gửi hàng",
            ]
        ) or bool(
            re.search(
                r"(?:họ\s*(?:và\s*)?tên|tên|ai|thông\s*tin|sđt|số\s*điện\s*thoại)\s*(?:của\s*)?(?:người\s*)?(?:tạo\s*đơn|đặt\s*đơn|gửi\s*hàng|gửi\s*đơn|chủ\s*đơn)",
                text_lower,
            )
        )
        if is_sender_creator_query:
            o = last_order or {}
            raw_sender = o.get("sender_name")
            clean_s = re.sub(r"(?<!\d)0\d{8,10}(?!\d)", "", str(raw_sender or "")).strip(" ,.-:;_/")
            order_sender = (
                clean_s
                if clean_s
                and clean_s.lower() not in ("khách hàng", "khach hang", "khách gửi", "khach gui")
                else None
            )
            # Prioritize exact sender saved on the order itself! Only fallback to session profile if no order exists yet.
            real_sender = order_sender or (customer_name if not o.get("order_code") else None)
            sender_phone = o.get("sender_phone") or (
                mask_phone(customer_phone) if (customer_phone and not o.get("order_code")) else None
            )
            pickup = o.get("pickup_address") or context.get("pickup_address")
            ocode = o.get("order_code")

            if ocode or real_sender or sender_phone or pickup:
                header = (
                    f"Dạ thông tin **người tạo đơn / người gửi** của đơn hàng **{ocode}** như sau ạ: 👤"
                    if ocode
                    else "Dạ thông tin **người đặt / người gửi** em đang ghi nhận trong phiên này như sau ạ: 👤"
                )
                parts = [header]
                if real_sender:
                    parts.append(f"• Họ và tên người tạo/gửi đơn: **{real_sender}**")
                else:
                    parts.append("• Họ và tên người tạo/gửi đơn: **Chưa cung cấp** (đơn cũ lưu mặc định _Khách gửi_)")
                if sender_phone:
                    parts.append(f"• Số điện thoại người gửi: **{sender_phone}**")
                else:
                    parts.append("• Số điện thoại người gửi: **Chưa cung cấp**")
                if pickup:
                    parts.append(f"• Địa chỉ lấy hàng: **{pickup}**")
                if o.get("receiver_name"):
                    r_ph = f" ({o['receiver_phone']})" if o.get("receiver_phone") else ""
                    parts.append(f"• Người nhận đơn này: **{o['receiver_name']}**{r_ph}")
                if not real_sender:
                    parts.append("\nKhi tạo đơn mới, em sẽ hỏi đầy đủ họ tên và SĐT người gửi để lưu chính xác trên từng vận đơn ạ! 😊")
                return "\n".join(parts)
            return (
                "Dạ hiện tại trong cuộc trò chuyện này chưa có đơn hàng hay thông tin người tạo đơn nào được lưu ạ. "
                "Anh/chị bấm **Tạo đơn giao hàng** để em hỗ trợ lên đơn mới nhé! 😊"
            )

        # ── 3b. Hỏi cụ thể về NGƯỜI NHẬN ("gửi cho ai", "người nhận là ai", "thông tin người nhận") ──
        if any(w in text_lower for w in ["cho ai", "người nhận", "ai nhận"]):
            if last_order and last_order.get("receiver_name"):
                recv_ph = f" – SĐT **{last_order['receiver_phone']}**" if last_order.get("receiver_phone") else ""
                addr = f", nhận tại **{last_order['delivery_address']}**" if last_order.get("delivery_address") else ""
                return (
                    f"Dạ đơn hàng **{last_order.get('order_code', '')}** lúc nãy {name_prefix} gửi cho người nhận là "
                    f"**{last_order['receiver_name']}**{recv_ph}{addr} ạ! 👤"
                )
            return "Dạ hiện chưa có thông tin người nhận nào được lưu trong cuộc trò chuyện này ạ."

        # ── 4. Hỏi cụ thể về ĐỊA CHỈ LẤY / GIAO ("lấy ở đâu", "giao đi đâu", "địa chỉ nãy") ──
        if any(w in text_lower for w in ["giao đi đâu", "giao tới đâu", "giao đến đâu", "lấy hàng ở đâu", "lấy ở đâu", "gửi từ đâu", "địa chỉ nãy"]):
            pickup = (last_order or {}).get("pickup_address") or context.get("pickup_address")
            delivery = (last_order or {}).get("delivery_address") or context.get("delivery_address")
            if pickup or delivery:
                code_note = f" (đơn **{last_order['order_code']}**)" if last_order and last_order.get("order_code") else ""
                return (
                    f"Dạ lộ trình lúc nãy của {name_prefix}{code_note} là:\n"
                    f"• Điểm lấy hàng: **{pickup or 'Chưa nhập'}**\n"
                    f"• Điểm giao hàng: **{delivery or 'Chưa nhập'}** 📍"
                )
            return "Dạ trước đó anh/chị chưa cung cấp địa chỉ lấy hoặc giao hàng ạ."

        # ── 5. Hỏi về ĐƠN HÀNG / MÃ ĐƠN / CƯỚC PHÍ vừa tạo ──
        is_asking_quote = any(
            w in text_lower
            for w in ["báo giá nãy", "báo giá vừa", "nãy báo giá"]
        )
        if is_asking_quote and last_quote and not last_order:
            q = last_quote
            return (
                f"Dạ báo giá gần nhất em tính cho {name_prefix} là:\n"
                f"• Tuyến: **{q.get('pickup', '—')} → {q.get('delivery', '—')}** ({q.get('weight', '—')})\n"
                f"• Gói dịch vụ: **{q.get('service_name', 'Tiêu chuẩn')}** ({q.get('delivery_time', '—')})\n"
                f"• Tổng cước: **{int(q['total_fee']):,}đ** 📋"
            )

        is_asking_order = any(
            w in text_lower
            for w in [
                "đơn nãy", "đơn vừa", "vừa tạo", "nãy tạo", "vừa đặt", "mới đặt", "đã đặt",
                "đơn tôi", "phí ship", "cước nãy", "phí nãy", "phí vừa", "bao nhiêu tiền",
                "nãy tôi phí", "nãy phí", "mã đơn", "thanh toán", "thu hộ", "mấy đơn",
                "đơn hàng", "đơn gì", "đơn của", "gửi là gì", "gửi những gì", "đã gửi",
                "đơn giao", "đơn gửi",
            ]
        )
        if is_asking_order:
            if last_order:
                o = last_order
                header = (
                    f"Dạ trong phiên này {name_prefix} đã tạo **{len(orders_created)} đơn hàng**. Đơn gần nhất là **{o.get('order_code', '')}**:"
                    if len(orders_created) > 1
                    else f"Dạ thông tin đơn hàng **{o.get('order_code', '')}** {name_prefix} vừa đặt lúc nãy đây ạ: 📦"
                )
                parts = [header]
                if o.get("item_type"):
                    w_str = f" ({o['weight_kg']:g} kg)" if o.get("weight_kg") is not None else ""
                    parts.append(f"• Hàng hóa: **{o['item_type']}**{w_str}")
                if o.get("sender_name"):
                    s_ph = f" ({o['sender_phone']})" if o.get("sender_phone") else ""
                    parts.append(f"• Người gửi (tạo đơn): **{o['sender_name']}**{s_ph}")
                if o.get("receiver_name"):
                    r_ph = f" ({o['receiver_phone']})" if o.get("receiver_phone") else ""
                    parts.append(f"• Người nhận: **{o['receiver_name']}**{r_ph}")
                if o.get("pickup_address") or o.get("delivery_address"):
                    parts.append(
                        f"• Hành trình: **{o.get('pickup_address', '—')} → {o.get('delivery_address', '—')}**"
                    )
                if o.get("service_type"):
                    parts.append(f"• Dịch vụ: **{o['service_type']}**")
                if o.get("shipping_fee"):
                    parts.append(f"• Tổng cước phí: **{o['shipping_fee']}**")
                if o.get("cod_amount") is not None:
                    cod_val = int(o["cod_amount"])
                    parts.append(f"• Thu hộ COD: **{cod_val:,}đ**" if cod_val > 0 else "• Thu hộ COD: **Không thu hộ (0đ)**")
                if o.get("payment_status_display"):
                    parts.append(f"• Thanh toán cước: **{o['payment_status_display']}**")
                elif o.get("payment_method"):
                    parts.append(f"• Thanh toán cước: **{o['payment_method']}**")
                return "\n".join(parts)
            elif last_quote:
                q = last_quote
                return (
                    f"Dạ lúc nãy em vừa báo giá tuyến **{q.get('pickup', '—')} → {q.get('delivery', '—')}** "
                    f"({q.get('weight', '—')}, gói **{q.get('service_name', 'Tiêu chuẩn')}**) với tổng cước là **{int(q['total_fee']):,}đ** ạ!"
                )
            elif order_codes:
                return f"Dạ lúc nãy trong cuộc trò chuyện có nhắc đến mã vận đơn **{order_codes[-1]}** ạ!"
            return "Dạ tính đến hiện tại anh/chị chưa hoàn tất đơn hàng nào trong cuộc trò chuyện này ạ."

        # ── 6. Hỏi tên ──
        if any(w in text_lower for w in ["tên tôi", "tên mình", "mình tên gì", "tôi tên gì", "nhớ tên"]):
            if customer_name:
                return f"Dạ em nhớ rõ ạ! Anh/chị tên là **{customer_name}** 😊."
            return "Dạ từ đầu cuộc trò chuyện anh/chị chưa giới thiệu tên cho em biết ạ."

        # ── 7. Hỏi SĐT ──
        if any(w in text_lower for w in ["số điện thoại", "sđt", "số của tôi"]):
            if customer_phone:
                return f"Dạ số điện thoại anh/chị đã cung cấp là **{mask_phone(customer_phone)}** ạ! 📱"
            return "Dạ trước đó anh/chị chưa gửi số điện thoại cá nhân cho em ạ."

        # ── 8. Hỏi câu đầu tiên ──
        if "câu đầu tiên" in text_lower:
            past_pairs = [p for p in qa_pairs if p["question"].strip().lower() != text_lower]
            if past_pairs:
                first = past_pairs[0]
                ans_note = f"\n• Mai đã trả lời: _{first['answer_summary']}_" if first.get("answer_summary") else ""
                return f"Dạ tin nhắn đầu tiên của {name_prefix} là:\n• **\"{first['question']}\"**{ans_note}"
            return "Dạ đây mới là câu hỏi đầu tiên của anh/chị trong cuộc trò chuyện này ạ!"

        # ── 9. Hỏi lịch sử những gì đã hỏi / trao đổi / tóm tắt ──
        past_pairs = [p for p in qa_pairs if p["question"].strip().lower() != text_lower]
        if not past_pairs and user_questions:
            raw_past = [
                q for q in user_questions
                if q.strip().lower() != text_lower and q.strip().lower() not in ConversationMemory.AUTO_GREETINGS
            ]
            if raw_past:
                bullets = "\n".join(f"{i + 1}. **\"{q}\"**" for i, q in enumerate(raw_past[-10:]))
                return f"Dạ từ nãy đến giờ {name_prefix} đã trao đổi với em các nội dung sau:\n{bullets}"

        if past_pairs:
            shown = past_pairs[-10:]
            lines = [f"Dạ em nhớ đầy đủ **{len(past_pairs)} nội dung** {name_prefix} đã trao đổi từ đầu phiên ạ:\n"]
            for item in shown:
                ans_part = f" ➔ _{item['answer_summary']}_" if item.get("answer_summary") else ""
                lines.append(f"**{item['index']}.** \"{item['question']}\"{ans_part}")

            if last_order:
                o = last_order
                item_str = f" ({o.get('item_type')}, {o.get('weight_kg'):g}kg)" if o.get("item_type") and o.get("weight_kg") is not None else ""
                lines.append(
                    f"\n📦 **Đơn hàng đã tạo:** **{o.get('order_code')}**{item_str} – giao đến **{o.get('delivery_address', '—')}** ({o.get('shipping_fee', '—')})."
                )
            return "\n".join(lines)

        return "Dạ em vẫn đang ghi nhớ cuộc trò chuyện của anh/chị tại đây ạ! Anh/chị cần hỏi thêm điều gì cứ nhắn cho Mai nhé 😊."
