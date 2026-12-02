import pytest
import pytest_asyncio
from backend import tools
from backend.database import init_db
from backend.tools import (
    tinh_phi_ship,
    tao_don_hang,
    tra_cuu_don_hang,
    huy_don_hang,
    tao_ticket_ho_tro,
    tao_thanh_toan,
    kiem_tra_thanh_toan,
)


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    await init_db()
    yield


@pytest.mark.asyncio
async def test_tinh_phi_ship_noi_thanh():
    res = await tinh_phi_ship(
        tinh_di="Hà Nội",
        tinh_den="Hà Nội",
        can_nang_kg=0.8,
        dich_vu="tieu_chuan",
    )
    assert res["region"] == "noi_thanh"
    assert res["shipping_fee"] == 15000
    assert res["total_fee"] == 15000


@pytest.mark.asyncio
async def test_tinh_phi_ship_lien_tinh_with_weight_and_cod():
    res = await tinh_phi_ship(
        tinh_di="Hà Nội",
        tinh_den="Đà Nẵng",
        can_nang_kg=2.5,
        dich_vu="nhanh",
        cod_amount=500000,
    )
    assert res["region"] == "lien_tinh"
    # Base nhanh lien_tinh: 40000 + weight 1-3kg: 5000 = 45000
    assert res["shipping_fee"] == 45000
    # COD 1% of 500k = 5000, min 10000 = 10000
    assert res["cod_fee"] == 10000
    assert res["total_fee"] == 55000


@pytest.mark.asyncio
async def test_tinh_phi_ship_invalid_weight():
    with pytest.raises(ValueError, match="Cân nặng"):
        await tinh_phi_ship("Hà Nội", "Hà Nội", can_nang_kg=35)

    with pytest.raises(ValueError, match="Cân nặng"):
        await tinh_phi_ship("Hà Nội", "Hà Nội", can_nang_kg=-1)


@pytest.mark.asyncio
async def test_tinh_phi_ship_hoa_toc_lien_tinh():
    with pytest.raises(ValueError, match="Hỏa tốc"):
        await tinh_phi_ship("Hà Nội", "TPHCM", can_nang_kg=1, dich_vu="hoa_toc")


@pytest.mark.asyncio
async def test_tao_don_hang_and_tracking():
    order = await tao_don_hang(
        session_id="test-session-1",
        sender_name="Nguyễn Văn A",
        sender_phone="0901234567",
        pickup_address="123 Cầu Giấy, Hà Nội",
        delivery_address="456 Hoàn Kiếm, Hà Nội",
        receiver_name="Trần Thị B",
        receiver_phone="0987654321",
        item_type="Quần áo",
        weight_kg=1.2,
        service_type="nhanh",
    )
    assert order["order_code"].startswith("GH-")
    assert order["status"] == "cho_lay_hang"

    # Tracking by code
    track_res = await tra_cuu_don_hang(order["order_code"])
    assert track_res["found"] is True
    assert track_res["order_code"] == order["order_code"]
    assert track_res["can_cancel"] is True
    assert len(track_res["timeline"]) > 0

    # Tracking by phone
    phone_res = await tra_cuu_don_hang("0987654321")
    assert phone_res["found"] is True
    assert phone_res["order_code"] == order["order_code"]


@pytest.mark.asyncio
async def test_tao_don_hang_retries_duplicate_order_code(monkeypatch):
    existing = await tao_don_hang(
        session_id="test-session-existing-code",
        sender_name="Nguyễn Văn A",
        sender_phone="0901234567",
        pickup_address="123 Cầu Giấy, Hà Nội",
        delivery_address="456 Hoàn Kiếm, Hà Nội",
        receiver_name="Trần Thị B",
        receiver_phone="0987654321",
        item_type="Quần áo",
        weight_kg=1.2,
        service_type="nhanh",
    )
    import uuid
    available_code = f"GH-999999-{uuid.uuid4().hex[:4].upper()}"
    codes = iter([existing["order_code"], available_code])
    monkeypatch.setattr(tools, "_generate_order_code", lambda: next(codes))

    order = await tao_don_hang(
        session_id="test-session-retry-code",
        sender_name="Nguyễn Văn A",
        sender_phone="0901234567",
        pickup_address="123 Cầu Giấy, Hà Nội",
        delivery_address="456 Hoàn Kiếm, Hà Nội",
        receiver_name="Trần Thị B",
        receiver_phone="0987654321",
        item_type="Quần áo",
        weight_kg=1.2,
        service_type="nhanh",
    )

    assert order["order_code"] == available_code


@pytest.mark.asyncio
async def test_huy_don_hang():
    order = await tao_don_hang(
        session_id="test-session-cancel",
        sender_name="Anh Nam",
        sender_phone="0912345678",
        pickup_address="Quận 1, TPHCM",
        delivery_address="Quận 3, TPHCM",
        receiver_name="Chị Lan",
        receiver_phone="0934567890",
        item_type="Tài liệu",
        weight_kg=0.5,
        service_type="tieu_chuan",
    )

    cancel_res = await huy_don_hang(order["order_code"], ly_do="Đổi ý không gửi nữa")
    assert cancel_res["success"] is True

    # Re-check status
    track_res = await tra_cuu_don_hang(order["order_code"])
    assert track_res["status"] == "da_huy"
    assert track_res["can_cancel"] is False


@pytest.mark.asyncio
async def test_support_ticket_and_payment():
    ticket = await tao_ticket_ho_tro(
        session_id="test-sess",
        loai="khieu_nai",
        noi_dung="Hàng bị móp hộp",
        so_dien_thoai="0905556677",
    )
    assert ticket["success"] is True
    assert ticket["ticket_code"].startswith("TK-")

    # Payment
    pay = await tao_thanh_toan("GH-260101-1111", "vietqr", 35000)
    assert pay["transaction_code"].startswith("PAY-")
    assert pay["qr_data"] is not None

    confirm = await kiem_tra_thanh_toan(pay["transaction_code"])
    assert confirm["success"] is True
    assert confirm["status"] == "thanh_cong"

