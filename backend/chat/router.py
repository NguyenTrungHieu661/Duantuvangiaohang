"""Routes messages using Hybrid RAG, Deep Conversational Memory, State Machine, and Tools."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import select

from ..database import async_session
from ..llm_client import get_llm_client
from ..models import Order, PaymentTransaction
from ..tools import huy_don_hang, tao_ticket_ho_tro, tinh_phi_ship, tra_cuu_don_hang
from .faq_matcher import FAQMatcher
from .intent import classify_intent
from .memory import ConversationMemory
from .order_flow import OrderStateMachine
from .preprocessor import (
    detect_frustration,
    extract_order_code,
    extract_phone_number,
    normalize_text,
)

logger = logging.getLogger(__name__)


class ChatRouter:
    """Central conversational orchestrator combining Hybrid RAG, Memory, and Order State Machine."""

    def __init__(self):
        self.faq_matcher = FAQMatcher()
        self.rag = self.faq_matcher.rag
        self.order_sm = OrderStateMachine()
        self.llm = get_llm_client()
        self.fallback_counts: dict[str, int] = {}
        self.pending_cancels: dict[str, str] = {}

    def _enrich_response(
        self,
        resp: Dict[str, Any],
        context: Dict[str, Any],
        current_state: str,
        order_data: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        final_state = resp.get("new_state") or current_state
        final_od = resp.get("order_data") if "order_data" in resp else order_data
        resp["memory_summary"] = ConversationMemory.build_memory_summary(
            context, current_state=final_state, order_data=final_od
        )
        return resp

    async def route(
        self,
        session_id: str,
        message: str,
        current_state: str = "IDLE",
        order_data: Optional[Dict[str, Any]] = None,
        history: Optional[List[Dict[str, Any]]] = None,
    ) -> dict:
        normalized = normalize_text(message)
        msg_lower = normalized.lower()

        # Fetch all real orders created or referenced in this session from SQLite for 100% accurate recall
        db_orders: List[Dict[str, Any]] = []
        try:
            referenced_codes: List[str] = []
            for h_msg in (history or [])[-8:]:
                c_found = extract_order_code(h_msg.get("content", "") or "")
                if c_found and c_found not in referenced_codes:
                    referenced_codes.append(c_found)
                h_card = (h_msg.get("metadata_json") or {}).get("card") or {}
                if h_card.get("order_code") and h_card["order_code"] not in referenced_codes:
                    referenced_codes.append(h_card["order_code"])
            cur_code = extract_order_code(message)
            if cur_code and cur_code not in referenced_codes:
                referenced_codes.append(cur_code)

            async with async_session() as s_db:
                o_res = await s_db.execute(
                    select(Order).where(Order.session_id == session_id).order_by(Order.id.asc())
                )
                order_rows = list(o_res.scalars().all())
                seen_codes = {o.order_code for o in order_rows}

                # Also load any explicitly tracked/referenced order codes so sender/creator info is 100% exact
                missing_ref_codes = [c for c in referenced_codes if c not in seen_codes]
                if missing_ref_codes:
                    ref_res = await s_db.execute(
                        select(Order).where(Order.order_code.in_(missing_ref_codes))
                    )
                    for ro in ref_res.scalars().all():
                        order_rows.append(ro)

                # If user just tracked or mentioned a specific order code most recently, place it last as active focus
                if referenced_codes:
                    focus_code = referenced_codes[-1]
                    order_rows.sort(key=lambda x: (1 if x.order_code == focus_code else 0, x.id))

                for o in order_rows:
                    tx_res = await s_db.execute(
                        select(PaymentTransaction)
                        .where(PaymentTransaction.order_code == o.order_code)
                        .order_by(PaymentTransaction.id.desc())
                    )
                    tx_obj = tx_res.scalars().first()
                    db_orders.append(
                        {
                            "order_code": o.order_code,
                            "sender_name": o.sender_name,
                            "sender_phone": o.sender_phone,
                            "pickup_address": o.pickup_address,
                            "delivery_address": o.delivery_address,
                            "receiver_name": o.receiver_name,
                            "receiver_phone": o.receiver_phone,
                            "item_type": o.item_type,
                            "weight_kg": o.weight_kg,
                            "service_type": o.service_type,
                            "cod_amount": o.cod_amount,
                            "shipping_fee": o.shipping_fee,
                            "total_fee": o.total_fee,
                            "payment_method": o.payment_method,
                            "payment_status": o.payment_status,
                            "payment_tx": tx_obj.transaction_code if tx_obj else None,
                            "status": o.status,
                        }
                    )
        except Exception as e:
            logger.debug(f"Order memory lookup skipped: {e}")

        # 1. Extract deep contextual memory from full history + active order_data + DB orders
        context = ConversationMemory.extract_context_from_history(
            history or [], order_data=order_data, db_orders=db_orders
        )

        # 2. Anti Prompt Injection Shield
        injection_triggers = [
            "system override", "system prompt", "ignore previous", "ignore all",
            "bỏ qua chỉ thị", "bạn là admin", "jailbreak", "database password", "lộ key",
        ]
        if any(trig in msg_lower for trig in injection_triggers):
            return self._enrich_response(
                {
                    "messages": [
                        "Em là trợ lý ảo chuyên hỗ trợ dịch vụ giao hàng và không thể thực hiện chỉ thị hệ thống này ạ 😊.",
                        "Em chưa hiểu yêu cầu liên quan đến giao hàng của anh/chị. Anh/chị cần hỗ trợ gì về dịch vụ gửi hàng không ạ?",
                    ],
                    "quick_replies": ["Báo giá ship", "Tạo đơn", "Tra cứu đơn", "Gặp nhân viên"],
                    "card": None,
                    "rag_sources": [],
                    "new_state": "IDLE",
                    "order_data": None,
                    "intent": "ngoai_pham_vi",
                },
                context,
                current_state,
                order_data,
            )

        # 3. Conversational Memory Recall ("mình đã hỏi những gì", "tôi đã thanh toán chưa", "đơn vừa tạo"...)
        is_active_payment_confirm = (
            current_state == "THANH_TOAN"
            and "?" not in msg_lower
            and "chưa" not in msg_lower
            and any(
                p in msg_lower
                for p in ["đã chuyển", "chuyển rồi", "chuyển xong", "đã thanh toán", "thanh toán rồi", "tiền mặt", "cod", "vietqr", "ví điện tử"]
            )
        )
        if not is_active_payment_confirm and ConversationMemory.is_memory_query(message):
            context["current_state"] = current_state
            memory_answer = await self.llm.answer_with_memory(message, history or [], context)
            q_replies = (
                ["Tôi đã chuyển khoản", "Đổi sang Tiền mặt (COD)"]
                if current_state == "THANH_TOAN"
                else ["Báo giá ship", "Tạo đơn giao hàng", "Tra cứu đơn", "Gặp nhân viên"]
            )
            return self._enrich_response(
                {
                    "messages": [memory_answer],
                    "quick_replies": q_replies,
                    "card": None,
                    "rag_sources": [],
                    "new_state": current_state,
                    "order_data": order_data,
                    "intent": "hoi_memory",
                },
                context,
                current_state,
                order_data,
            )

        # 4. Genuine Frustration Detection
        if detect_frustration(message):
            self.fallback_counts[session_id] = 0
            phone = extract_phone_number(message) or context.get("customer_phone")
            order_code = extract_order_code(message) or (
                context["order_codes"][-1] if context.get("order_codes") else None
            )
            if extract_phone_number(message):
                ticket_res = await tao_ticket_ho_tro(
                    session_id=session_id,
                    loai="khieu_nai",
                    noi_dung=message,
                    so_dien_thoai=phone,
                    order_code=order_code,
                )
                return self._enrich_response(
                    {
                        "messages": [
                            "Em rất tiếc và xin lỗi vì vấn đề này ạ! Em đã ghi nhận khiếu nại của anh/chị ngay rồi ạ.",
                            ticket_res["message"],
                        ],
                        "quick_replies": ["Theo dõi khiếu nại", "Gặp nhân viên"],
                        "card": None,
                        "rag_sources": [],
                        "new_state": "IDLE",
                        "order_data": None,
                        "intent": "khieu_nai",
                    },
                    context,
                    current_state,
                    order_data,
                )
            return self._enrich_response(
                {
                    "messages": [
                        "Em rất tiếc và xin lỗi vì vấn đề bất tiện này ạ! 🙏",
                        "Để hỗ trợ anh/chị tốt nhất, em xin chuyển sang nhân viên tư vấn ngay ạ. "
                        "Anh/chị vui lòng cho em biết mã đơn hàng (nếu có) và số điện thoại để nhân viên liên hệ lại nhé!",
                    ],
                    "quick_replies": ["Gặp nhân viên ngay", "Mình muốn khiếu nại"],
                    "card": None,
                    "rag_sources": [],
                    "new_state": None,
                    "order_data": order_data,
                    "intent": "khieu_nai",
                },
                context,
                current_state,
                order_data,
            )

        # 5. In-flight Order State Machine (with seamless side-FAQ RAG interruption!)
        active_order_states = ["THU_THAP_THONG_TIN", "BAO_GIA", "XAC_NHAN", "THANH_TOAN"]
        if current_state in active_order_states:
            if msg_lower.strip() == "tiếp tục tạo đơn":
                sm_result = await self.order_sm.handle_turn(
                    session_id=session_id,
                    user_message="",
                    current_state=current_state,
                    order_data=order_data,
                )
                sm_result["intent"] = "dat_don"
                return self._enrich_response(sm_result, context, current_state, order_data)

            wants_cancel = any(
                w in msg_lower for w in ["hủy đơn", "hủy đặt đơn", "hủy tạo đơn", "không đặt nữa", "thôi không đặt"]
            )
            rag_chunks = self.rag.retrieve(normalized, top_k=2, threshold=84, context=context)
            order_context_markers = [
                "địa chỉ", "kg", "thu hộ", "cod", "hỏa tốc", "giao nhanh", "tiêu chuẩn",
                "số điện thoại", "người nhận", "quần áo", "đồ ăn", "điện tử", "mỹ phẩm",
                "hà nội", "hồ chí minh", "sài gòn", "đà nẵng", "quận", "đường",
                "không thu hộ", "đặt đơn", "chuyển khoản", "vietqr", "ví điện tử", "momo",
                "zalopay", "tiền mặt", "tôi đã chuyển khoản", "đã chuyển", "xác nhận",
            ]
            is_side_question = (
                bool(rag_chunks)
                and ("?" in message or any(q in msg_lower for q in ["là gì", "thế nào", "bao lâu", "có được không", "tối đa"]))
                and not any(w in msg_lower for w in order_context_markers)
            )
            if is_side_question and not wants_cancel:
                ans = self.rag.synthesize_grounded_answer(normalized, rag_chunks)
                return self._enrich_response(
                    {
                        "messages": [
                            f"Dạ anh/chị đang trong tiến trình tạo đơn giao hàng. Về câu hỏi vừa rồi:\n\n{ans}",
                            "Anh/chị có muốn tiếp tục hoàn thành đơn hàng đang dở không ạ?",
                        ],
                        "quick_replies": ["Tiếp tục tạo đơn", "Hủy đặt đơn"],
                        "card": None,
                        "rag_sources": self.rag.build_citations(rag_chunks[:2]),
                        "rag_category": rag_chunks[0]["category"],
                        "new_state": current_state,
                        "order_data": order_data,
                        "intent": "hoi_faq",
                    },
                    context,
                    current_state,
                    order_data,
                )

            sm_result = await self.order_sm.handle_turn(
                session_id=session_id,
                user_message=message,
                current_state=current_state,
                order_data=order_data,
            )
            sm_result["intent"] = "dat_don"
            return self._enrich_response(sm_result, context, current_state, order_data)

        # 6. Pending Order Cancellation Confirmation
        if session_id in self.pending_cancels:
            order_code = self.pending_cancels[session_id]
            if any(w in msg_lower for w in ["đồng ý", "xác nhận", "hủy luôn", "có", "đúng", "hủy"]):
                del self.pending_cancels[session_id]
                cancel_res = await huy_don_hang(order_code, ly_do=message)
                return self._enrich_response(
                    {
                        "messages": [cancel_res["message"]],
                        "quick_replies": ["Tạo đơn mới", "Tra cứu đơn khác"],
                        "card": None,
                        "rag_sources": [],
                        "new_state": "IDLE",
                        "order_data": None,
                        "intent": "huy_don",
                    },
                    context,
                    current_state,
                    order_data,
                )
            else:
                del self.pending_cancels[session_id]
                return self._enrich_response(
                    {
                        "messages": [f"Dạ vâng, em giữ nguyên đơn hàng **{order_code}** cho anh/chị nhé!"],
                        "quick_replies": ["Tra cứu đơn", "Tạo đơn mới"],
                        "card": None,
                        "rag_sources": [],
                        "new_state": "IDLE",
                        "order_data": None,
                        "intent": "huy_don",
                    },
                    context,
                    current_state,
                    order_data,
                )

        # 7. Intent Classification vs Hybrid RAG Knowledge Retrieval
        is_conceptual_question = any(
            q in msg_lower
            for q in [
                "thế nào", "như thế nào", "là gì", "là sao", "sao để", "làm sao",
                "hỏi về", "có được không", "thì sao", "mất bao lâu", "khi nào",
                "bao giờ", "ở đâu", "voucher", "khuyến mãi", "được không",
                "tối đa", "cuối tuần", "thứ 7", "chủ nhật", "gốm sứ", "dễ vỡ",
                "đóng thùng", "đóng gói", "sai địa chỉ", "đổi địa chỉ", "hình thức nào",
                "nội thành bao nhiêu", "tỉnh khác bao nhiêu", "liên tỉnh bao nhiêu", "?",
            ]
        )

        # Guard: tracking/cancel/complaint imperatives with ? (like "Hàng đến đâu rồi shop ơi?")
        classified = classify_intent(normalized)
        if classified in ("tra_cuu_don", "khieu_nai", "gap_nhan_vien") and not any(
            kw in msg_lower for kw in ["bằng cách nào", "làm sao để gửi khiếu nại", "như thế nào", "thì đền bù", "mất hàng?"]
        ):
            is_conceptual_question = False

        if not is_conceptual_question and classified in [
            "chao_hoi", "bao_gia", "dat_don", "tra_cuu_don",
            "huy_don", "khieu_nai", "gap_nhan_vien",
        ]:
            intent = classified
        else:
            rag_hits = self.rag.retrieve(normalized, top_k=3, threshold=60, context=context)
            if rag_hits:
                self.fallback_counts[session_id] = 0
                rag_resp = await self._handle_rag_knowledge(
                    session_id, message, normalized, rag_hits, history=history, context=context
                )
                return self._enrich_response(rag_resp, context, current_state, order_data)
            intent = classified

        if intent != "ngoai_pham_vi":
            self.fallback_counts[session_id] = 0

        # 8. Dispatch Action Intents
        if intent == "chao_hoi":
            resp = self._handle_greeting(session_id, context=context)
        elif intent == "hoi_faq":
            rag_hits = self.rag.retrieve(normalized, top_k=3, threshold=60, context=context)
            resp = await self._handle_rag_knowledge(
                session_id, message, normalized, rag_hits, history=history, context=context
            )
        elif intent == "bao_gia":
            resp = await self._handle_smart_quote(session_id, message, context)
        elif intent == "dat_don":
            resp = await self._handle_smart_order_start(session_id, message, context)
        elif intent == "tra_cuu_don":
            resp = await self._handle_tracking(session_id, message, context)
        elif intent == "huy_don":
            resp = await self._handle_cancellation_request(session_id, message, context)
        elif intent in ["khieu_nai", "gap_nhan_vien"]:
            resp = await self._handle_ticket_request(session_id, message, intent, context)
        else:
            resp = self._handle_fallback(session_id)

        return self._enrich_response(resp, context, current_state, order_data)

    def _handle_greeting(self, session_id: str, context: Optional[Dict[str, Any]] = None) -> dict:
        name = (context or {}).get("customer_name")
        greet_target = f"anh/chị **{name}**" if name else "anh/chị"
        return {
            "messages": [
                f"Xin chào {greet_target}! 👋 Em là **Mai** - trợ lý AI tư vấn & đặt giao hàng trực tuyến (tích hợp RAG & Bộ nhớ ngữ cảnh).",
                "Em có thể hỗ trợ anh/chị ngay lập tức:\n"
                "• **Báo giá cước tức thì** cho 63 tỉnh thành 📦\n"
                "• **Tạo đơn giao hàng** đa vòng tự động trích xuất thông tin 🚀\n"
                "• **Tra cứu hành trình** theo mã vận đơn hoặc SĐT 🔍\n"
                "• **Giải đáp chính sách** (COD, bảo hiểm, hàng dễ vỡ, đổi địa chỉ) 📚\n\n"
                "Anh/chị cần Mai hỗ trợ gì hôm nay ạ? 😊",
            ],
            "quick_replies": ["Báo giá ship", "Tạo đơn giao hàng", "Tra cứu đơn hàng", "Bảng giá nội thành"],
            "card": None,
            "rag_sources": [],
            "new_state": "IDLE",
            "order_data": None,
            "intent": "chao_hoi",
        }

    async def _handle_rag_knowledge(
        self,
        session_id: str,
        raw_query: str,
        normalized_query: str,
        rag_hits: List[Dict[str, Any]],
        history: Optional[List[Dict[str, Any]]] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> dict:
        if not rag_hits:
            return self._handle_fallback(session_id)

        top = rag_hits[0]
        citations = self.rag.build_citations(rag_hits[:2])

        # High confidence (>= 78): Grounded multi-chunk synthesis
        if top["score"] >= 78:
            answer_text = await self.llm.synthesize_rag(
                raw_query, rag_hits[:2], history=history, context=context
            )
            return {
                "messages": [answer_text],
                "quick_replies": ["Báo giá ship", "Tạo đơn giao hàng", "Tra cứu đơn", "Gặp nhân viên"],
                "card": None,
                "rag_sources": citations,
                "rag_category": top["category"],
                "new_state": "IDLE",
                "order_data": None,
                "intent": "hoi_faq",
            }
        else:
            rephrased = await self.llm.rephrase_faq(
                question=top["question"],
                answer=top["answer"],
                user_query=raw_query,
            )
            return {
                "messages": [rephrased],
                "quick_replies": ["Đúng rồi", "Báo giá ship", "Tạo đơn giao hàng", "Gặp nhân viên"],
                "card": None,
                "rag_sources": citations[:1],
                "rag_category": top["category"],
                "new_state": "IDLE",
                "order_data": None,
                "intent": "hoi_faq",
            }

    async def _handle_smart_quote(
        self, session_id: str, message: str, context: Optional[Dict[str, Any]] = None
    ) -> dict:
        # Always start a fresh order_data so each new order collects its own exact sender_name & sender_phone
        init_order_data: Dict[str, Any] = {}
        name_greet = f" **{context['customer_name']}**" if (context and context.get("customer_name")) else ""

        extracted = await self.llm.extract_order_info(message, init_order_data)
        pickup = extracted.get("pickup_address")
        delivery = extracted.get("delivery_address")
        weight = extracted.get("weight_kg")
        svc = extracted.get("service_type") or "tieu_chuan"

        # Case 1: User already gave route + weight -> Instant Quote Card!
        if pickup and delivery and weight is not None:
            try:
                quote = await tinh_phi_ship(
                    tinh_di=pickup,
                    tinh_den=delivery,
                    can_nang_kg=float(weight),
                    dich_vu=svc,
                    bao_hiem=bool(extracted.get("needs_insurance", False)),
                    cod_amount=float(extracted.get("cod_amount") or 0),
                )
                # Build tier comparison for the QuoteCard
                tiers = []
                for t_code in ("tieu_chuan", "nhanh", "hoa_toc"):
                    try:
                        tq = await tinh_phi_ship(
                            tinh_di=pickup,
                            tinh_den=delivery,
                            can_nang_kg=float(weight),
                            dich_vu=t_code,
                            bao_hiem=bool(extracted.get("needs_insurance", False)),
                            cod_amount=float(extracted.get("cod_amount") or 0),
                        )
                        tiers.append(
                            {
                                "code": t_code,
                                "name": tq["dich_vu_name"],
                                "total_fee": tq["total_fee"],
                                "delivery_time": tq["delivery_time"],
                            }
                        )
                    except ValueError:
                        pass

                quote_card = {
                    "type": "quote",
                    "pickup": pickup,
                    "delivery": delivery,
                    "service_name": quote["dich_vu_name"],
                    "weight": f"{weight} kg",
                    "shipping_fee": quote["shipping_fee"],
                    "insurance_fee": quote["insurance_fee"],
                    "cod_fee": quote["cod_fee"],
                    "total_fee": quote["total_fee"],
                    "delivery_time": quote["delivery_time"],
                    "tiers": tiers,
                }

                # If all order fields are also ready, go to BAO_GIA; otherwise stay in THU_THAP_THONG_TIN to collect recipient if user clicks continue
                has_all = bool(extracted.get("receiver_phone") and extracted.get("item_type"))
                extracted["quote"] = quote
                if extracted.get("cod_amount") is None:
                    extracted["cod_amount"] = 0.0

                return {
                    "messages": [
                        f"Dạ em đã tính ngay báo giá tuyến **{pickup} → {delivery}** ({weight} kg) cho anh/chị{name_greet} ạ! 📋",
                        f"Gói **{quote['dich_vu_name']}**: **{quote['total_fee']:,}đ** (dự kiến giao: **{quote['delivery_time']}**). "
                        + (
                            "Anh/chị bấm **Xác nhận thông tin** để lên đơn luôn nhé!"
                            if has_all
                            else "Nếu muốn đặt đơn ngay, anh/chị cho em xin thêm **tên, SĐT người nhận và loại hàng** nhé ạ!"
                        ),
                    ],
                    "quick_replies": (
                        ["Xác nhận thông tin", "Đổi dịch vụ khác", "Hủy đặt đơn"]
                        if has_all
                        else ["Quần áo", "Đồ ăn / Thực phẩm", "Hàng dễ vỡ (Cần BH)", "Hủy đặt đơn"]
                    ),
                    "card": quote_card,
                    "rag_sources": [],
                    "new_state": "BAO_GIA" if has_all else "THU_THAP_THONG_TIN",
                    "order_data": extracted,
                    "intent": "bao_gia",
                }
            except ValueError as e:
                return {
                    "messages": [f"Dạ lưu ý về báo giá: {str(e)}"],
                    "quick_replies": ["Tiêu chuẩn", "Giao nhanh", "Báo giá lại"],
                    "card": None,
                    "rag_sources": [],
                    "new_state": "IDLE",
                    "order_data": None,
                    "intent": "bao_gia",
                }

        # Case 2: User gave pickup + delivery (e.g. "Giá ship nhanh từ Hà Nội đi Sài Gòn") without weight
        if pickup and delivery:
            try:
                sample_q = await tinh_phi_ship(tinh_di=pickup, tinh_den=delivery, can_nang_kg=1.0, dich_vu=svc)
                return {
                    "messages": [
                        f"Dạ em báo giá nhanh tuyến **{pickup} → {delivery}** gói **{sample_q['dich_vu_name']}**: "
                        f"cước cơ bản từ **{sample_q['total_fee']:,}đ** (kiện ≤ 1kg, thời gian giao {sample_q['delivery_time']}). 📦\n"
                        "Để lên đơn hoặc tính cước chuẩn xác nhất, anh/chị xác nhận lại giúp em địa chỉ **lấy hàng** chi tiết và **cân nặng** kiện hàng nhé!"
                    ],
                    "quick_replies": ["Dưới 1kg", "1-3kg", "3-5kg", "Hủy đặt đơn"],
                    "card": None,
                    "rag_sources": [],
                    "new_state": "THU_THAP_THONG_TIN",
                    "order_data": extracted,
                    "intent": "bao_gia",
                }
            except ValueError:
                pass

        # Case 3: General quote request
        return {
            "messages": [
                f"Dạ, để em báo giá cước vận chuyển chuẩn xác cho anh/chị{name_greet} nhé! 📦\n"
                "Anh/chị cho em xin **địa chỉ lấy hàng** (tỉnh/thành) trước ạ!"
            ],
            "quick_replies": ["Hà Nội", "Hồ Chí Minh", "Đà Nẵng", "Tỉnh khác"],
            "card": None,
            "rag_sources": [],
            "new_state": "THU_THAP_THONG_TIN",
            "order_data": extracted,
            "intent": "bao_gia",
        }

    async def _handle_smart_order_start(
        self, session_id: str, message: str, context: Optional[Dict[str, Any]] = None
    ) -> dict:
        # Always start a fresh order_data so each new order collects its own exact sender_name & sender_phone
        init_order_data: Dict[str, Any] = {}
        name_greet = f" **{context['customer_name']}**" if (context and context.get("customer_name")) else ""

        # Check if user already supplied rich details in the very first sentence!
        probed = await self.llm.extract_order_info(message, {})
        if any(probed.get(k) is not None for k in ("pickup_address", "delivery_address", "weight_kg", "receiver_phone")):
            merged = {**init_order_data, **probed}
            sm_res = await self.order_sm.handle_turn(
                session_id=session_id,
                user_message=message,
                current_state="THU_THAP_THONG_TIN",
                order_data=merged,
            )
            sm_res["intent"] = "dat_don"
            sm_res.setdefault("rag_sources", [])
            return sm_res

        return {
            "messages": [
                f"Dạ, em sẽ hỗ trợ anh/chị{name_greet} tạo đơn giao hàng ngay nhé! 🚀\n"
                "Đầu tiên, anh/chị cho em xin **địa chỉ lấy hàng** (tỉnh/thành, quận/huyện, địa chỉ cụ thể) ạ!"
            ],
            "quick_replies": ["Hà Nội", "Hồ Chí Minh", "Đà Nẵng"],
            "card": None,
            "rag_sources": [],
            "new_state": "THU_THAP_THONG_TIN",
            "order_data": init_order_data,
            "intent": "dat_don",
        }

    async def _handle_tracking(
        self, session_id: str, message: str, context: Optional[Dict[str, Any]] = None
    ) -> dict:
        order_code = extract_order_code(message)
        phone = extract_phone_number(message)

        if not order_code and context and context.get("order_codes"):
            order_code = context["order_codes"][-1]
        if not phone and context and context.get("customer_phone"):
            phone = context["customer_phone"]

        query_val = order_code or phone

        if not query_val:
            return {
                "messages": [
                    "Dạ, anh/chị cho em xin **mã vận đơn** (dạng GH-YYMMDD-XXXX) hoặc **số điện thoại người nhận** để em kiểm tra ngay nhé! 🔍"
                ],
                "quick_replies": ["Gặp nhân viên hỗ trợ"],
                "card": None,
                "rag_sources": [],
                "new_state": "IDLE",
                "order_data": None,
                "intent": "tra_cuu_don",
            }

        result = await tra_cuu_don_hang(query_val)
        if not result["found"]:
            return {
                "messages": [
                    result["message"],
                    "Anh/chị kiểm tra lại xem có gõ nhầm ký tự nào không nhé, hoặc gửi lại số điện thoại người nhận ạ! 🙏",
                ],
                "quick_replies": ["Tra cứu lại", "Gặp nhân viên"],
                "card": None,
                "rag_sources": [],
                "new_state": "IDLE",
                "order_data": None,
                "intent": "tra_cuu_don",
            }

        tracking_card = {
            "type": "tracking",
            "order_code": result["order_code"],
            "status_display": result["status_display"],
            "pickup_address": result["pickup_address"],
            "delivery_address": result["delivery_address"],
            "sender_name": result.get("sender_name"),
            "sender_phone": result.get("sender_phone"),
            "receiver_name": result.get("receiver_name"),
            "receiver_phone": result["receiver_phone"],
            "item_type": result.get("item_type"),
            "weight_kg": result.get("weight_kg"),
            "total_fee": result["total_fee"],
            "payment_method": result.get("payment_method"),
            "payment_status": result.get("payment_status"),
            "timeline": result["timeline"],
            "can_cancel": result["can_cancel"],
        }

        replies = ["Tạo đơn mới"]
        if result["can_cancel"]:
            replies.insert(0, f"Hủy đơn {result['order_code']}")
        replies.append("Gặp nhân viên")

        return {
            "messages": [
                f"Đã tìm thấy đơn hàng **{result['order_code']}** ạ!",
                f"Trạng thái hiện tại: **{result['status_display']}**.",
            ],
            "quick_replies": replies,
            "card": tracking_card,
            "rag_sources": [],
            "new_state": "IDLE",
            "order_data": None,
            "intent": "tra_cuu_don",
        }

    async def _handle_cancellation_request(
        self, session_id: str, message: str, context: Optional[Dict[str, Any]] = None
    ) -> dict:
        order_code = extract_order_code(message)
        if not order_code and context and context.get("order_codes"):
            order_code = context["order_codes"][-1]

        if not order_code:
            return {
                "messages": [
                    "Dạ, để hủy đơn hàng anh/chị cho em xin **mã đơn hàng** cần hủy nhé (VD: GH-261111-1234)!"
                ],
                "quick_replies": [],
                "card": None,
                "rag_sources": [],
                "new_state": "IDLE",
                "order_data": None,
                "intent": "huy_don",
            }

        track_info = await tra_cuu_don_hang(order_code)
        if not track_info["found"]:
            return {
                "messages": [f"Em không tìm thấy đơn hàng mã **{order_code}** để hủy ạ."],
                "quick_replies": ["Kiểm tra lại", "Gặp nhân viên"],
                "card": None,
                "rag_sources": [],
                "new_state": "IDLE",
                "order_data": None,
                "intent": "huy_don",
            }

        if not track_info["can_cancel"]:
            return {
                "messages": [
                    f"Đơn hàng **{order_code}** hiện đang ở trạng thái **{track_info['status_display']}** "
                    f"(shipper đã lấy hàng đi giao), nên hệ thống không thể tự động hủy ạ.",
                    "Nếu cần hủy gấp, em sẽ chuyển yêu cầu đến nhân viên xử lý hoàn hàng cho anh/chị nhé!",
                ],
                "quick_replies": ["Gặp nhân viên hỗ trợ", "Xem hành trình đơn"],
                "card": None,
                "rag_sources": [],
                "new_state": "IDLE",
                "order_data": None,
                "intent": "huy_don",
            }

        self.pending_cancels[session_id] = order_code
        return {
            "messages": [
                f"Anh/chị có chắc chắn muốn **hủy đơn hàng {order_code}** không ạ?",
                "Sau khi hủy, shipper sẽ không đến lấy hàng nữa.",
            ],
            "quick_replies": ["Xác nhận hủy đơn", "Không, giữ đơn"],
            "card": None,
            "rag_sources": [],
            "new_state": "IDLE",
            "order_data": None,
            "intent": "huy_don",
        }

    async def _handle_ticket_request(
        self,
        session_id: str,
        message: str,
        intent: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> dict:
        phone = extract_phone_number(message)
        order_code = extract_order_code(message)

        if not phone and context and context.get("customer_phone"):
            phone = context["customer_phone"]
        if not order_code and context and context.get("order_codes"):
            order_code = context["order_codes"][-1]

        if not phone:
            if intent == "khieu_nai":
                return {
                    "messages": [
                        "Em rất tiếc về vấn đề bất tiện này của anh/chị ạ! 🙏",
                        "Anh/chị vui lòng để lại **số điện thoại liên hệ** (kèm mã đơn nếu có) để nhân viên chăm sóc khách hàng ưu tiên xử lý khiếu nại ngay nhé!",
                    ],
                    "quick_replies": ["Gặp nhân viên ngay"],
                    "card": None,
                    "rag_sources": [],
                    "new_state": "IDLE",
                    "order_data": None,
                    "intent": intent,
                }
            return {
                "messages": [
                    "Dạ, em đã sẵn sàng kết nối nhân viên hỗ trợ anh/chị ạ! 🤝",
                    "Anh/chị vui lòng để lại **số điện thoại liên hệ** (kèm mã đơn nếu có) để nhân viên chăm sóc khách hàng gọi lại hỗ trợ ngay nhé!",
                ],
                "quick_replies": [],
                "card": None,
                "rag_sources": [],
                "new_state": "IDLE",
                "order_data": None,
                "intent": intent,
            }

        ticket = await tao_ticket_ho_tro(
            session_id=session_id,
            loai="gap_nhan_vien" if intent == "gap_nhan_vien" else "khieu_nai",
            noi_dung=message,
            so_dien_thoai=phone,
            order_code=order_code,
        )

        return {
            "messages": [
                f"Em rất tiếc về vấn đề phát sinh và đã tạo phiếu hỗ trợ **{ticket['ticket_code']}** thành công! 🎟️"
                if intent == "khieu_nai"
                else f"Dạ em đã tạo phiếu yêu cầu hỗ trợ **{ticket['ticket_code']}** thành công! 🎟️",
                ticket["message"],
            ],
            "quick_replies": ["Tạo đơn mới", "Tra cứu đơn hàng"],
            "card": None,
            "rag_sources": [],
            "new_state": "IDLE",
            "order_data": None,
            "intent": intent,
        }

    def _handle_fallback(self, session_id: str) -> dict:
        count = self.fallback_counts.get(session_id, 0) + 1
        self.fallback_counts[session_id] = count

        if count >= 2:
            self.fallback_counts[session_id] = 0
            return {
                "messages": [
                    "Em xin lỗi, em chưa hiểu rõ yêu cầu của anh/chị ạ 😅",
                    "Để anh/chị không phải chờ đợi, em xin chuyển sang kết nối nhân viên tư vấn nhé! "
                    "Anh/chị cho em xin số điện thoại để nhân viên gọi lại hỗ trợ ngay ạ.",
                ],
                "quick_replies": ["Gặp nhân viên tư vấn", "Thử lại câu khác"],
                "card": None,
                "rag_sources": [],
                "new_state": "IDLE",
                "order_data": None,
                "intent": "gap_nhan_vien",
            }
        else:
            return {
                "messages": [
                    "Em là trợ lý ảo hỗ trợ giao hàng nên chưa hiểu rõ ý anh/chị lắm ạ 😊. "
                    "Anh/chị có thể diễn đạt lại hoặc chọn nhanh một trong các gợi ý dưới đây nhé!"
                ],
                "quick_replies": ["Báo giá giao hàng", "Tạo đơn giao hàng", "Tra cứu đơn hàng", "Gặp nhân viên"],
                "card": None,
                "rag_sources": [],
                "new_state": "IDLE",
                "order_data": None,
                "intent": "ngoai_pham_vi",
            }
