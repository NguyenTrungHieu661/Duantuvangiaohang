import pytest
import pytest_asyncio
from backend.database import init_db
from backend.chat.order_flow import OrderStateMachine


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    await init_db()
    yield


@pytest.mark.asyncio
async def test_order_full_happy_path():
    sm = OrderStateMachine()
    session_id = "test-sm-happy"
    order_data = {}

    # Turn 1: Pickup address
    t1 = await sm.handle_turn(session_id, "123 Cầu Giấy, Hà Nội", "THU_THAP_THONG_TIN", order_data)
    assert t1["new_state"] == "THU_THAP_THONG_TIN"
    order_data = t1["order_data"]
    assert order_data["pickup_address"] == "123 Cầu Giấy, Hà Nội"

    # Turn 2: Delivery address
    t2 = await sm.handle_turn(session_id, "456 Hoàn Kiếm, Hà Nội", "THU_THAP_THONG_TIN", order_data)
    order_data = t2["order_data"]
    assert order_data["delivery_address"] == "456 Hoàn Kiếm, Hà Nội"

    # Turn 3a: Sender contact
    t2b = await sm.handle_turn(session_id, "Nguyễn Trung Hiếu - 0901234567", "THU_THAP_THONG_TIN", order_data)
    order_data = t2b["order_data"]
    assert order_data["sender_name"] == "Nguyễn Trung Hiếu"
    assert order_data["sender_phone"] == "0901234567"

    # Turn 3b: Receiver contact
    t3 = await sm.handle_turn(session_id, "Nguyễn Văn Nam 0987654321", "THU_THAP_THONG_TIN", order_data)
    order_data = t3["order_data"]
    assert order_data["receiver_phone"] == "0987654321"

    # Turn 4: Item type
    t4 = await sm.handle_turn(session_id, "Quần áo thời trang", "THU_THAP_THONG_TIN", order_data)
    order_data = t4["order_data"]
    assert order_data["item_type"] is not None

    # Turn 5: Weight
    t5 = await sm.handle_turn(session_id, "2kg", "THU_THAP_THONG_TIN", order_data)
    order_data = t5["order_data"]
    assert order_data["weight_kg"] == 2.0

    # Turn 6: Service
    t6 = await sm.handle_turn(session_id, "Giao nhanh", "THU_THAP_THONG_TIN", order_data)
    order_data = t6["order_data"]
    assert order_data["service_type"] == "nhanh"

    # Turn 7: COD -> Transition to BAO_GIA!
    t7 = await sm.handle_turn(session_id, "Không thu hộ", "THU_THAP_THONG_TIN", order_data)
    assert t7["new_state"] == "BAO_GIA"
    assert t7["card"] is not None
    assert t7["card"]["type"] == "quote"
    order_data = t7["order_data"]

    # Turn 8: Confirm quote -> Transition to XAC_NHAN
    t8 = await sm.handle_turn(session_id, "Xác nhận thông tin", "BAO_GIA", order_data)
    assert t8["new_state"] == "XAC_NHAN"
    assert t8["card"]["type"] == "order_summary"
    order_data = t8["order_data"]

    # Turn 9: Confirm order -> Transition to THANH_TOAN
    t9 = await sm.handle_turn(session_id, "Xác nhận đặt đơn", "XAC_NHAN", order_data)
    assert t9["new_state"] == "THANH_TOAN"
    assert t9["card"]["type"] == "payment_selection"
    order_data = t9["order_data"]

    # Turn 10: Choose Cash on Delivery -> HOAN_TAT!
    t10 = await sm.handle_turn(session_id, "Tiền mặt (COD)", "THANH_TOAN", order_data)
    assert t10["new_state"] == "HOAN_TAT"
    assert t10["card"]["type"] == "order_success"
    assert t10["card"]["order_code"].startswith("GH-")


@pytest.mark.asyncio
async def test_order_multi_info_in_one_sentence():
    sm = OrderStateMachine()
    session_id = "test-sm-multi"
    order_data = {}

    # User says: "Mình gửi 2kg quần áo từ Hà Nội đến Đà Nẵng, giao nhanh cho Nam 0912345678 không cod"
    msg = "Mình gửi 2kg quần áo từ Hà Nội đến Đà Nẵng, giao nhanh cho Nam 0912345678 không cod"
    t1 = await sm.handle_turn(session_id, msg, "THU_THAP_THONG_TIN", order_data)
    order_data = t1["order_data"]

    # System extracted weight, phone, service, cod
    assert order_data.get("weight_kg") == 2.0
    assert order_data.get("receiver_phone") == "0912345678"
    assert order_data.get("service_type") == "nhanh"
    assert order_data.get("cod_amount") == 0.0


@pytest.mark.asyncio
async def test_order_invalid_phone_number():
    sm = OrderStateMachine()
    session_id = "test-sm-phone"
    order_data = {
        "pickup_address": "Quận 1, TPHCM",
        "delivery_address": "Quận 7, TPHCM",
    }

    t = await sm.handle_turn(session_id, "Người nhận tên Hùng sđt 123456", "THU_THAP_THONG_TIN", order_data)
    assert t["new_state"] == "THU_THAP_THONG_TIN"
    # Doesn't advance with bad phone


@pytest.mark.asyncio
async def test_order_user_cancels():
    sm = OrderStateMachine()
    session_id = "test-sm-cancel"
    order_data = {"pickup_address": "Hà Nội"}

    t = await sm.handle_turn(session_id, "Thôi không đặt nữa, hủy đặt đơn", "THU_THAP_THONG_TIN", order_data)
    assert t["new_state"] == "IDLE"
    assert "hủy" in t["messages"][0].lower()

