"""Tests for Chatbot Conversation Memory & Context Awareness."""

import pytest
from httpx import ASGITransport, AsyncClient

from backend.chat.memory import ConversationMemory
from backend.chat.router import ChatRouter
from backend.main import app


def test_memory_extraction_name_phone_code():
    history = [
        {"role": "user", "content": "Chào em, mình tên là Minh Tuấn, số điện thoại 0987654321"},
        {"role": "assistant", "content": "Dạ em chào anh Minh Tuấn ạ!"},
        {"role": "user", "content": "Em kiểm tra giúp đơn GH-261111-9999 xem shipper tới chưa"},
        {"role": "assistant", "content": "Dạ đơn hàng đang được xử lý ạ."},
    ]
    context = ConversationMemory.extract_context_from_history(history)

    assert context["customer_name"] == "Minh Tuấn"
    assert context["customer_phone"] == "0987654321"
    assert "GH-261111-9999" in context["order_codes"]
    assert len(context["user_questions"]) == 2


def test_memory_query_detection():
    assert ConversationMemory.is_memory_query("Nãy tôi hỏi những gì?") is True
    assert ConversationMemory.is_memory_query("tôi tên gì vậy bạn") is True
    assert ConversationMemory.is_memory_query("sđt của tôi là gì") is True
    assert ConversationMemory.is_memory_query("em có nhớ tôi không") is True
    assert ConversationMemory.is_memory_query("mã đơn nãy tôi vừa hỏi") is True
    assert ConversationMemory.is_memory_query("Giá ship từ Hà Nội vào Sài Gòn bao nhiêu?") is False


def test_rule_based_memory_answer():
    context = {
        "customer_name": "Thu Trang",
        "customer_phone": "0912345678",
        "order_codes": ["GH-261111-1234"],
        "user_questions": ["Báo giá ship", "Hàng dễ vỡ có đền bù không", "tôi tên gì"],
    }

    ans_name = ConversationMemory.answer_memory_query("Tôi tên là gì?", context)
    assert "Thu Trang" in ans_name

    ans_phone = ConversationMemory.answer_memory_query("Số điện thoại của tôi là gì?", context)
    assert "091****678" in ans_phone

    ans_order = ConversationMemory.answer_memory_query("Mã đơn nãy tôi vừa gửi là gì?", context)
    assert "GH-261111-1234" in ans_order

    ans_history = ConversationMemory.answer_memory_query("Nãy tôi hỏi những gì?", context)
    assert "Báo giá ship" in ans_history


@pytest.mark.asyncio
async def test_router_context_memory_flow():
    router = ChatRouter()
    session_id = "test_memory_session_1"

    history = [
        {"role": "user", "content": "Tôi là Hùng, sđt 0905123456"},
        {"role": "assistant", "content": "Dạ em chào anh Hùng ạ!"},
    ]

    # Query 1: Ask name
    res1 = await router.route(
        session_id=session_id,
        message="Tôi tên gì?",
        history=history,
    )
    assert any("Hùng" in m for m in res1["messages"])

    # Query 2: Ask phone
    res2 = await router.route(
        session_id=session_id,
        message="SĐT của tôi là số nào?",
        history=history,
    )
    assert any("090****456" in m for m in res2["messages"])

    # Query 3: Tracking with implicit code from memory
    history_with_order = history + [
        {"role": "user", "content": "Đơn của tôi là GH-261111-1234 nhé"},
        {"role": "assistant", "content": "Dạ em ghi nhận mã đơn GH-261111-1234."},
    ]
    res3 = await router.route(
        session_id=session_id,
        message="Tra cứu đơn hàng",
        history=history_with_order,
    )
    # Should use GH-261111-1234 from memory
    assert any("GH-261111-1234" in m for m in res3["messages"]) or (res3.get("card") and res3["card"].get("order_code") == "GH-261111-1234")


@pytest.mark.asyncio
async def test_api_history_endpoints():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        sess_id = "test_api_hist_session"

        # 1. Send first message
        res1 = await client.post(
            "/api/chat",
            json={"session_id": sess_id, "message": "Tôi là Nam, muốn hỏi giá ship"},
        )
        assert res1.status_code == 200

        # 2. Retrieve history
        get_res = await client.get(f"/api/chat/history?session_id={sess_id}")
        assert get_res.status_code == 200
        data = get_res.json()
        assert data["session_id"] == sess_id
        assert len(data["messages"]) >= 2
        assert any("Tôi là Nam" in m["content"] for m in data["messages"])

        # 3. Next question asking name (memory check via API)
        res2 = await client.post(
            "/api/chat",
            json={"session_id": sess_id, "message": "Tôi tên gì?"},
        )
        assert res2.status_code == 200
        msg_contents = " ".join([m["content"] for m in res2.json()["messages"]])
        assert "Nam" in msg_contents

        # 4. Clear history
        del_res = await client.delete(f"/api/chat/history?session_id={sess_id}")
        assert del_res.status_code == 200
        assert del_res.json()["status"] == "cleared"

        # Verify history is now empty
        get_res2 = await client.get(f"/api/chat/history?session_id={sess_id}")
        assert len(get_res2.json()["messages"]) == 0


@pytest.mark.asyncio
async def test_sender_and_placer_info_not_confused_with_new_order():
    """Regression: 'Họ tên người đặt' & 'thông tin người gửi' must recall sender info, not start a new order."""
    from backend.chat.intent import classify_intent

    assert classify_intent("Họ tên người đặt") != "dat_don"
    assert classify_intent("thông tin người gửi") != "dat_don"
    assert ConversationMemory.is_memory_query("Họ tên người đặt") is True
    assert ConversationMemory.is_memory_query("thông tin người gửi") is True

    router = ChatRouter()
    history = [
        {"role": "user", "content": "Tôi tên Nguyễn Trung Hiếu, SĐT 0909888777"},
        {
            "role": "assistant",
            "content": "Đơn hàng GH-261202-5678 đã được tạo thành công!",
            "metadata_json": {
                "card": {
                    "type": "order_success",
                    "order_code": "GH-261202-5678",
                    "sender_name": "Nguyễn Trung Hiếu",
                    "sender_phone": "090****777",
                    "pickup": "Quận 1, TP.HCM",
                    "delivery": "Quận Cầu Giấy, Hà Nội",
                    "receiver_name": "Trần Văn B",
                    "receiver_phone": "091****321",
                    "item_type": "Quần áo",
                    "weight": "2 kg",
                    "shipping_fee": "40,000đ",
                }
            },
        },
    ]

    res1 = await router.route("sess_sender_check", "Họ tên người đặt", current_state="IDLE", history=history)
    assert res1["intent"] == "hoi_memory"
    assert res1["new_state"] == "IDLE"
    text1 = " ".join(res1["messages"])
    assert "Nguyễn Trung Hiếu" in text1
    assert "địa chỉ lấy hàng" not in text1.lower() or "Quận 1, TP.HCM" in text1

    res2 = await router.route("sess_sender_check", "thông tin người gửi", current_state="IDLE", history=history)
    assert res2["intent"] == "hoi_memory"
    assert res2["new_state"] == "IDLE"
    text2 = " ".join(res2["messages"])
    assert "Nguyễn Trung Hiếu" in text2
    assert "Quận 1, TP.HCM" in text2

    # Exact user queries: "họ và tên tạo đơn", "họ tên tạo đơn", "ai tạo đơn"
    for q in ("họ và tên tạo đơn", "họ tên tạo đơn", "ai tạo đơn", "Thông Tin Người gửi là ai"):
        assert classify_intent(q) != "dat_don", f"Misclassified as dat_don: {q}"
        assert ConversationMemory.is_memory_query(q) is True, f"Missed memory query: {q}"
        r_q = await router.route("sess_sender_check", q, current_state="IDLE", history=history)
        assert r_q["intent"] == "hoi_memory"
        assert r_q["new_state"] == "IDLE"
        assert "Nguyễn Trung Hiếu" in " ".join(r_q["messages"])


@pytest.mark.asyncio
async def test_exact_order_sender_not_overwritten_by_old_session_phone_and_session_delete():
    """Ensure a new order in an existing session records the exact sender name & phone typed for that order."""
    import uuid
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        sess = f"sess_multi_ord_{uuid.uuid4().hex[:8]}"

        # User mentioned an older phone earlier in chat
        await client.post("/api/chat", json={"session_id": sess, "message": "Tôi là Khách Cũ, sđt 0788546664"})

        # Now user creates a brand new order with a DIFFERENT sender phone and underscore separator
        flow = [
            "Tạo đơn giao hàng",
            "Thành Phố quy nhơn",
            "thành phố hồ chí minh",
            "Nguyễn Trung Hiếu _0799436766",
            "Nguyễn Văn Anh _0901234567",
            "Mỹ phẩm",
            "Dưới 1kg",
            "Tiêu chuẩn (2-3 ngày)",
            "Thu hộ 500,000đ",
            "Xác nhận thông tin",
            "Xác nhận đặt đơn",
            "Tiền mặt (COD)",
        ]
        last_res = None
        for msg in flow:
            r = await client.post("/api/chat", json={"session_id": sess, "message": msg})
            assert r.status_code == 200
            last_res = r.json()

        assert last_res["card"]["type"] == "order_success"
        assert last_res["card"]["sender_name"] == "Nguyễn Trung Hiếu"
        assert last_res["card"]["sender_phone"] == "079****766"
        assert last_res["card"]["receiver_name"] == "Nguyễn Văn Anh"

        # Ask "họ và tên tạo đơn" -> must return Nguyễn Trung Hiếu & 079****766 (NOT 078****664!)
        r_who = await client.post("/api/chat", json={"session_id": sess, "message": "họ và tên tạo đơn"})
        ans_who = " ".join(m["content"] for m in r_who.json()["messages"])
        assert "Nguyễn Trung Hiếu" in ans_who
        assert "079****766" in ans_who
        assert "078****664" not in ans_who

        # Ask "Đơn giao là gì" & "đơn gửi là món gì" -> must NOT start a new order!
        r_dg = await client.post("/api/chat", json={"session_id": sess, "message": "Đơn giao là gì"})
        assert r_dg.json()["current_state"] in ("IDLE", "HOAN_TAT")
        assert "Mỹ phẩm" in " ".join(m["content"] for m in r_dg.json()["messages"])

        r_mon = await client.post("/api/chat", json={"session_id": sess, "message": "đơn gửi là món gì"})
        assert r_mon.json()["current_state"] in ("IDLE", "HOAN_TAT")
        assert "Mỹ phẩm" in " ".join(m["content"] for m in r_mon.json()["messages"])

        # Ask "thông tin đơn hàng gửi là gì" -> must include both sender and receiver
        r_ord = await client.post("/api/chat", json={"session_id": sess, "message": "thông tin đơn hàng gửi là gì"})
        ans_ord = " ".join(m["content"] for m in r_ord.json()["messages"])
        assert "Nguyễn Trung Hiếu" in ans_ord
        assert "Nguyễn Văn Anh" in ans_ord

        # Test batch delete sessions API
        del_res = await client.delete(f"/api/chat/sessions?session_ids={sess}")
        assert del_res.status_code == 200
        assert del_res.json()["status"] == "deleted"



