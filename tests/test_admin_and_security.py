import pytest
import pytest_asyncio
import base64
from httpx import AsyncClient, ASGITransport
from backend.main import app
from backend.database import init_db
from backend.tools import tao_ticket_ho_tro, tao_don_hang


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    await init_db()
    yield


@pytest.mark.asyncio
async def test_admin_auth_failed():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # No auth
        res = await client.get("/admin")
        assert res.status_code == 401

        # Wrong password
        bad_auth = base64.b64encode(b"admin:wrongpassword").decode("utf-8")
        res2 = await client.get("/admin", headers={"Authorization": f"Basic {bad_auth}"})
        assert res2.status_code == 401


@pytest.mark.asyncio
async def test_admin_auth_success_and_views():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        auth = base64.b64encode(b"admin:admin123").decode("utf-8")
        headers = {"Authorization": f"Basic {auth}"}

        # Dashboard HTML
        res = await client.get("/admin", headers=headers)
        assert res.status_code == 200
        assert "Mai Delivery - Quản Trị Hệ Thống" in res.text

        # Create sample ticket
        await tao_ticket_ho_tro(
            session_id="adm-sess",
            loai="ho_tro",
            noi_dung="Test admin ticket view",
            so_dien_thoai="0901234567"
        )

        # Tickets API
        res_t = await client.get("/admin/tickets", headers=headers)
        assert res_t.status_code == 200
        tickets = res_t.json()
        assert len(tickets) > 0
        assert any("Test admin ticket" in t["content"] for t in tickets)

        # Orders API
        res_o = await client.get("/admin/orders", headers=headers)
        assert res_o.status_code == 200


@pytest.mark.asyncio
async def test_spa_index_served():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/")
        assert res.status_code == 200
        assert "root" in res.text or "Mai - Trợ lý Giao Hàng" in res.text

