import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from backend.main import app
from backend.database import init_db


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    await init_db()
    yield


@pytest.mark.asyncio
async def test_health_endpoint():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_chat_greeting():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat", json={"message": "Xin chào Mai"})
        assert response.status_code == 200
        data = response.json()
        assert "session_id" in data
        assert len(data["messages"]) > 0
        assert any("Mai" in m["content"] for m in data["messages"])
        assert len(data["quick_replies"]) > 0


@pytest.mark.asyncio
async def test_chat_faq():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat", json={"message": "COD là gì"})
        assert response.status_code == 200
        data = response.json()
        content = " ".join([m["content"] for m in data["messages"]])
        assert "Cash On Delivery" in content or "thu hộ" in content


@pytest.mark.asyncio
async def test_chat_frustration():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat", json={"message": "Lừa đảo hả, hàng bị mất rồi"})
        assert response.status_code == 200
        data = response.json()
        content = " ".join([m["content"] for m in data["messages"]])
        assert "xin lỗi" in content.lower()
        assert any("nhân viên" in qr.lower() for qr in data["quick_replies"])


@pytest.mark.asyncio
async def test_chat_fallback_and_second_fallback():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # First fallback
        res1 = await client.post("/api/chat", json={"message": "blablabla xyz123"})
        assert res1.status_code == 200
        data1 = res1.json()
        session_id = data1["session_id"]
        content1 = " ".join([m["content"] for m in data1["messages"]])
        assert "chưa hiểu rõ" in content1.lower()

        # Second fallback in same session
        res2 = await client.post("/api/chat", json={"session_id": session_id, "message": "abcxyz qwerty"})
        assert res2.status_code == 200
        data2 = res2.json()
        content2 = " ".join([m["content"] for m in data2["messages"]])
        assert "chuyển" in content2.lower() and "nhân viên" in content2.lower()


@pytest.mark.asyncio
async def test_vietqr_payment_confirmation_creates_success_card():
    import uuid
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        session_id = f"payment-flow-regression-{uuid.uuid4().hex[:8]}"
        flow = [
            "Tôi muốn tạo đơn giao hàng",
            "123 Cầu Giấy, Hà Nội",
            "456 Hoàn Kiếm, Hà Nội",
            "Trần Minh Anh - 0901234567",
            "Nguyễn Văn Nam - 0987654321",
            "Quần áo",
            "1-3kg",
            "Giao nhanh",
            "Không thu hộ",
            "Xác nhận thông tin",
            "Xác nhận đặt đơn",
            "Chuyển khoản VietQR",
            "Tôi đã chuyển khoản",
        ]

        for message in flow:
            response = await client.post("/api/chat", json={"session_id": session_id, "message": message})
            assert response.status_code == 200

        final = response.json()
        assert final["card"]["type"] == "order_success"
        assert final["card"]["sender_name"] == "Trần Minh Anh"
        assert final["card"]["sender_phone"] == "090****567"
        assert "GH-" in final["card"]["order_code"]
