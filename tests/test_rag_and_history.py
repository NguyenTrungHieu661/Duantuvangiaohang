"""Comprehensive tests for Hybrid RAG Engine, Multi-Session History, Card Persistence & Smart Quote."""

import uuid
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from backend.chat.faq_matcher import FAQMatcher
from backend.chat.rag_engine import RAGEngine
from backend.database import async_session, init_db
from backend.main import app
from backend.models import Order, PaymentTransaction
from backend.security import rate_limiter
from sqlalchemy import select


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    rate_limiter.ip_records.clear()
    rate_limiter.session_records.clear()
    await init_db()
    yield


def test_rag_hybrid_and_embedding_retrieval():
    rag = RAGEngine()
    assert len(rag.documents) >= 22

    # Specific region match beats generic fee FAQ
    hits_inner = rag.retrieve("Phí ship nội thành bao nhiêu tiền vậy em?")
    assert len(hits_inner) >= 1
    assert hits_inner[0]["id"] == 13
    assert "15,000đ" in hits_inner[0]["answer"]

    # Dense vector cosine retrieval works via FAQMatcher.match_embedding
    matcher = FAQMatcher()
    emb_hit = matcher.match_embedding("đóng thùng xốp chống sốc cho kiện hàng")
    assert emb_hit is not None
    doc, sim = emb_hit
    assert doc["id"] == 17
    assert sim >= 0.28

    # Out-of-domain queries return empty
    assert rag.retrieve("Thủ đô của nước Úc là thành phố nào?") == []


def test_rag_contextual_followup_rewriting():
    rag = RAGEngine()
    rewritten = rag.rewrite_followup_query(
        "Còn ngoại thành thì sao?",
        context={"last_rag_category": "phi_ship"},
    )
    assert "Phí giao hàng" in rewritten
    hits = rag.retrieve("Còn ngoại thành thì sao?", context={"last_rag_category": "phi_ship"})
    assert len(hits) >= 1
    assert "20,000đ" in hits[0]["answer"]


@pytest.mark.asyncio
async def test_multi_turn_history_recall_and_session_list():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        sess_1 = f"sess_rag_mem_{uuid.uuid4().hex[:8]}"
        sess_2 = f"sess_rag_other_{uuid.uuid4().hex[:8]}"

        # Turn 1: Greet + introduce name & phone
        r1 = await client.post(
            "/api/chat",
            json={"session_id": sess_1, "message": "Chào Mai, mình tên là Hoàng Long, sđt 0912345678"},
        )
        assert r1.status_code == 200

        # Turn 2: Ask RAG question
        r2 = await client.post(
            "/api/chat",
            json={"session_id": sess_1, "message": "COD là gì và phí thu hộ bao nhiêu?"},
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["rag_sources"] is not None and len(d2["rag_sources"]) >= 1
        assert "Cash On Delivery" in d2["messages"][0]["content"]

        # Turn 3: Follow-up RAG question using contextual memory
        r3 = await client.post(
            "/api/chat",
            json={"session_id": sess_1, "message": "Phí ship nội thành bao nhiêu?"},
        )
        assert r3.status_code == 200

        # Turn 4: Instant one-shot quote
        r4 = await client.post(
            "/api/chat",
            json={"session_id": sess_1, "message": "Báo giá gửi 2kg từ Hà Nội đi Đà Nẵng giao nhanh"},
        )
        assert r4.status_code == 200
        d4 = r4.json()
        assert d4["card"] is not None
        assert d4["card"]["type"] == "quote"
        assert d4["card"]["total_fee"] == 45000
        assert len(d4["card"]["tiers"]) >= 2

        # Reset state out of order flow so we test general memory recall cleanly
        await client.post(
            "/api/chat",
            json={"session_id": sess_1, "message": "Hủy đặt đơn"},
        )

        # Turn 5: Ask Mai what we have asked from the start!
        r5 = await client.post(
            "/api/chat",
            json={"session_id": sess_1, "message": "Nãy giờ mình đã hỏi những gì?"},
        )
        assert r5.status_code == 200
        recall_text = " ".join(m["content"] for m in r5.json()["messages"])
        assert "Hoàng Long" in recall_text
        assert "COD là gì" in recall_text
        assert "Phí ship nội thành" in recall_text

        # Turn 6: Ask first question recall
        r6 = await client.post(
            "/api/chat",
            json={"session_id": sess_1, "message": "Câu đầu tiên mình hỏi là gì?"},
        )
        assert r6.status_code == 200
        assert "Hoàng Long" in r6.json()["messages"][0]["content"]

        # Create a second session
        await client.post(
            "/api/chat",
            json={"session_id": sess_2, "message": "Hỏa tốc giao trong bao lâu?"},
        )

        # Verify GET /api/chat/sessions returns both sessions with rich titles & counts
        sess_res = await client.get(f"/api/chat/sessions?session_ids={sess_1},{sess_2}")
        assert sess_res.status_code == 200
        sessions_list = sess_res.json()["sessions"]
        assert len(sessions_list) == 2
        s1_meta = next(s for s in sessions_list if s["session_id"] == sess_1)
        assert s1_meta["question_count"] >= 5
        assert s1_meta["customer_name"] == "Hoàng Long"

        # Verify GET /api/chat/history restores persisted cards AND rag_sources!
        hist_res = await client.get(f"/api/chat/history?session_id={sess_1}")
        assert hist_res.status_code == 200
        hist_data = hist_res.json()
        assert any(m.get("card") and m["card"].get("type") == "quote" for m in hist_data["messages"])
        assert any(m.get("rag_sources") for m in hist_data["messages"])
        assert hist_data["memory_summary"]["customer_name"] == "Hoàng Long"
        assert hist_data["memory_summary"]["customer_phone_masked"] == "091****678"


@pytest.mark.asyncio
async def test_order_item_and_detail_memory_recall():
    """Verify exact scenario: after placing an order, 'tôi nãy gửi hàng gì vậy' recalls item_type & order details."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        sess = f"sess_order_mem_{uuid.uuid4().hex[:8]}"
        flow = [
            "Tôi muốn tạo đơn giao hàng",
            "123 Cầu Giấy, Hà Nội",
            "456 Hoàn Kiếm, Hà Nội",
            "Nguyễn Trung Hiếu - 0901234567",
            "Nguyễn Văn Nam - 0987654321",
            "Quần áo thời trang",
            "2kg",
            "Giao nhanh",
            "Không thu hộ",
            "Xác nhận thông tin",
            "Xác nhận đặt đơn",
            "Tiền mặt (COD)",
        ]
        for m in flow:
            r = await client.post("/api/chat", json={"session_id": sess, "message": m})
            assert r.status_code == 200

        # Exact question from user's screenshot!
        r_item = await client.post("/api/chat", json={"session_id": sess, "message": "tôi nãy gửi hàng gì vậy"})
        assert r_item.status_code == 200
        ans_item = " ".join(m["content"] for m in r_item.json()["messages"])
        assert "Quần áo" in ans_item
        assert "địa chỉ lấy hàng" not in ans_item.lower()

        r_weight = await client.post("/api/chat", json={"session_id": sess, "message": "nãy gửi mấy kg vậy"})
        assert "2 kg" in " ".join(m["content"] for m in r_weight.json()["messages"])

        r_recv = await client.post("/api/chat", json={"session_id": sess, "message": "lúc nãy gửi cho ai"})
        assert "Nguyễn Văn Nam" in " ".join(m["content"] for m in r_recv.json()["messages"])

        r_sender = await client.post("/api/chat", json={"session_id": sess, "message": "Thông tin người gửi hàng"})
        ans_sender = " ".join(m["content"] for m in r_sender.json()["messages"])
        assert "Nguyễn Trung Hiếu" in ans_sender
        assert "090****567" in ans_sender
        assert "123 Cầu Giấy, Hà Nội" in ans_sender


@pytest.mark.asyncio
async def test_quick_quote_calculator_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/quote/quick",
            json={
                "pickup_address": "Hà Nội",
                "delivery_address": "Hà Nội",
                "weight_kg": 1.5,
                "needs_insurance": True,
                "item_value": 1000000,
                "cod_amount": 500000,
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert len(data["tiers"]) == 3  # Nội thành supports all 3 tiers including Hỏa tốc
        std_tier = next(t for t in data["tiers"] if t["dich_vu"] == "tieu_chuan")
        # 15000 base + 5000 weight + 15000 insurance + 10000 cod = 45000
        assert std_tier["total_fee"] == 45000


@pytest.mark.asyncio
async def test_vietqr_payment_confirmation_and_cod_200k_extraction():
    """
    Regression test for real user bug:
    1. Generic 'tôi muốn gửi hàng' is not mistakenly saved as pickup_address.
    2. 'Thu hộ 200,000đ' extracts cod_amount=200000 (not 0 from '0đ' substring).
    3. Confirming 'Tôi đã chuyển khoản' links PaymentTransaction to real GH-... order_code.
    4. Asking 'và tôi đã thanh toán chưa' confirms 'ĐÃ GHI NHẬN thanh toán thành công'.
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        sess = f"sess_vietqr_bug_{uuid.uuid4().hex[:8]}"

        # Start order, then send generic intent phrase again -> must still ask pickup_address
        await client.post("/api/chat", json={"session_id": sess, "message": "Tạo đơn giao hàng"})
        r_re = await client.post("/api/chat", json={"session_id": sess, "message": "tôi muốn gửi hàng"})
        assert "địa chỉ lấy hàng" in " ".join(m["content"] for m in r_re.json()["messages"]).lower()

        steps = [
            "Hà Nội",
            "Đà Nẵng",
            "Lê Văn An - 0905556666",
            "Trần Thị Mai - 0912345678",
            "Mỹ phẩm",
            "1-3kg",
            "Giao nhanh (1-2 ngày)",
            "Thu hộ 200,000đ",
        ]
        last_resp = None
        for s in steps:
            res = await client.post("/api/chat", json={"session_id": sess, "message": s})
            assert res.status_code == 200
            last_resp = res.json()

        # Quote must include 10,000đ COD fee (since 200,000đ > 0)
        assert last_resp["card"]["type"] == "quote"
        assert last_resp["card"]["cod_fee"] == 10000

        await client.post("/api/chat", json={"session_id": sess, "message": "Xác nhận thông tin"})
        await client.post("/api/chat", json={"session_id": sess, "message": "Xác nhận đặt đơn"})

        r_qr = await client.post("/api/chat", json={"session_id": sess, "message": "Chuyển khoản VietQR"})
        assert r_qr.json()["card"]["type"] == "qr_payment"

        r_paid = await client.post("/api/chat", json={"session_id": sess, "message": "Tôi đã chuyển khoản"})
        d_paid = r_paid.json()
        assert d_paid["card"]["type"] == "order_success"
        assert d_paid["card"]["payment_status"] == "da_thanh_toan"
        assert d_paid["card"]["cod_amount"] == 200000.0
        order_code = d_paid["card"]["order_code"]
        assert order_code.startswith("GH-")

        # Verify DB linkage in both Order and PaymentTransaction
        async with async_session() as db:
            o_row = (await db.execute(select(Order).where(Order.order_code == order_code))).scalar_one()
            assert o_row.payment_status == "da_thanh_toan"
            assert o_row.cod_amount == 200000.0
            assert o_row.pickup_address == "Hà Nội"

            tx_row = (
                await db.execute(select(PaymentTransaction).where(PaymentTransaction.order_code == order_code))
            ).scalar_one()
            assert tx_row.status == "thanh_cong"

        # Now ask the exact question from the user's screenshot!
        r_ask = await client.post("/api/chat", json={"session_id": sess, "message": "và tôi đã thanh toán chưa"})
        assert r_ask.status_code == 200
        ask_reply = " ".join(m["content"] for m in r_ask.json()["messages"])
        assert "ĐÃ GHI NHẬN" in ask_reply
        assert "chưa ghi nhận" not in ask_reply.lower()
        assert order_code in ask_reply
        assert "VietQR" in ask_reply
