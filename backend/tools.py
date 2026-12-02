"""Delivery business tools with validation and mock SQLite data storage."""

import json
import random
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .database import async_session
from .models import Order, OrderTracking, PaymentTransaction, Ticket
from .chat.preprocessor import mask_phone


def _load_pricing_data() -> dict:
    """Load pricing tables from data/bang_phi.json."""
    pricing_file = Path(__file__).resolve().parent.parent / "data" / "bang_phi.json"
    with open(pricing_file, "r", encoding="utf-8") as f:
        return json.load(f)


def _validate_vn_phone(phone: str) -> bool:
    """Validate 10-digit Vietnamese phone number."""
    cleaned = re.sub(r"[\s.-]", "", phone)
    return bool(re.match(r"^0[35789]\d{8}$", cleaned))


def _classify_region(tinh_di: str, tinh_den: str) -> str:
    """Classify delivery region: noi_thanh, ngoai_thanh, or lien_tinh."""
    di = tinh_di.strip().lower()
    den = tinh_den.strip().lower()

    if di == den:
        return "noi_thanh"
    
    # Check if both are in same metro area
    metro_hcm = ["hồ chí minh", "tp.hcm", "tphcm", "sài gòn", "bình dương", "đồng nai"]
    metro_hn = ["hà nội", "bắc ninh", "hưng yên"]

    if any(m in di for m in metro_hcm) and any(m in den for m in metro_hcm):
        return "ngoai_thanh"
    if any(m in di for m in metro_hn) and any(m in den for m in metro_hn):
        return "ngoai_thanh"

    return "lien_tinh"


async def tinh_phi_ship(
    tinh_di: str,
    tinh_den: str,
    can_nang_kg: float,
    dich_vu: str = "tieu_chuan",
    bao_hiem: bool = False,
    gia_tri_hang: float = 0.0,
    cod_amount: float = 0.0,
) -> Dict[str, Any]:
    """Calculate shipping fee based on data/bang_phi.json."""
    pricing = _load_pricing_data()

    if can_nang_kg <= 0:
        raise ValueError("Cân nặng phải lớn hơn 0kg")
    if can_nang_kg > pricing.get("max_weight_kg", 30):
        raise ValueError(f"Cân nặng tối đa là {pricing.get('max_weight_kg', 30)}kg")
    if cod_amount > pricing.get("max_cod_amount", 20000000):
        raise ValueError("Số tiền thu hộ COD tối đa là 20,000,000đ")

    region = _classify_region(tinh_di, tinh_den)

    # Base rate
    base_rates = pricing["base_rates"].get(region, pricing["base_rates"]["lien_tinh"])
    if dich_vu not in base_rates or base_rates[dich_vu] is None:
        if dich_vu == "hoa_toc" and region == "lien_tinh":
            raise ValueError("Dịch vụ Hỏa tốc hiện chưa hỗ trợ tuyến liên tỉnh. Vui lòng chọn Tiêu chuẩn hoặc Nhanh.")
        dich_vu = "tieu_chuan"

    base_fee = base_rates[dich_vu]

    # Weight surcharge
    weight_fee = 0
    for bracket in pricing["weight_surcharge"]:
        if bracket["from_kg"] < can_nang_kg <= bracket["to_kg"]:
            weight_fee = bracket["fee"]
            break
    if can_nang_kg > 20:
        weight_fee = 70000

    shipping_fee = base_fee + weight_fee

    # Insurance fee
    insurance_fee = 0.0
    if bao_hiem and gia_tri_hang > 0:
        insurance_fee = max(
            gia_tri_hang * pricing.get("insurance_rate", 0.015),
            pricing.get("insurance_min", 5000),
        )

    # COD fee
    cod_fee = 0.0
    if cod_amount > 0:
        cod_fee = max(
            cod_amount * pricing.get("cod_rate", 0.01),
            pricing.get("cod_min", 10000),
        )

    total_fee = shipping_fee + insurance_fee + cod_fee

    delivery_time_map = pricing.get("delivery_time", {}).get(region, {})
    delivery_time = delivery_time_map.get(dich_vu, "2-3 ngày")

    dich_vu_name = {
        "tieu_chuan": "Tiêu chuẩn",
        "nhanh": "Giao nhanh",
        "hoa_toc": "Hỏa tốc",
    }.get(dich_vu, dich_vu)

    return {
        "region": region,
        "dich_vu": dich_vu,
        "dich_vu_name": dich_vu_name,
        "shipping_fee": int(shipping_fee),
        "insurance_fee": int(insurance_fee),
        "cod_fee": int(cod_fee),
        "total_fee": int(total_fee),
        "delivery_time": delivery_time,
    }


def _generate_order_code() -> str:
    """Format: GH-YYMMDD-XXXX."""
    date_str = datetime.now().strftime("%y%m%d")
    rand_suffix = f"{random.randint(1000, 9999)}"
    return f"GH-{date_str}-{rand_suffix}"


def _generate_ticket_code() -> str:
    """Format: TK-YYMMDD-XXXX."""
    date_str = datetime.now().strftime("%y%m%d")
    rand_suffix = f"{random.randint(1000, 9999)}"
    return f"TK-{date_str}-{rand_suffix}"


async def tao_don_hang(
    session_id: str,
    sender_name: str,
    sender_phone: str,
    pickup_address: str,
    delivery_address: str,
    receiver_name: str,
    receiver_phone: str,
    item_type: str,
    weight_kg: float,
    service_type: str,
    needs_insurance: bool = False,
    dimensions: Optional[str] = None,
    cod_amount: float = 0.0,
    payment_method: str = "cod",
) -> Dict[str, Any]:
    """Create a new delivery order and save to SQLite."""
    if not _validate_vn_phone(receiver_phone):
        raise ValueError("Số điện thoại người nhận không hợp lệ (cần 10 chữ số, bắt đầu bằng 03, 05, 07, 08, 09)")
    if sender_phone and not _validate_vn_phone(sender_phone):
        raise ValueError("Số điện thoại người gửi không hợp lệ")

    quote = await tinh_phi_ship(
        tinh_di=pickup_address,
        tinh_den=delivery_address,
        can_nang_kg=weight_kg,
        dich_vu=service_type,
        bao_hiem=needs_insurance,
        cod_amount=cod_amount,
    )

    async with async_session() as db:
        order = None
        for _ in range(10):
            order_code = _generate_order_code()
            candidate = Order(
                order_code=order_code,
                session_id=session_id,
                sender_name=sender_name or "Khách hàng",
                sender_phone=sender_phone or receiver_phone,
                pickup_address=pickup_address,
                delivery_address=delivery_address,
                receiver_name=receiver_name,
                receiver_phone=receiver_phone,
                item_type=item_type,
                needs_insurance=needs_insurance,
                weight_kg=weight_kg,
                dimensions=dimensions,
                service_type=service_type,
                cod_amount=cod_amount,
                shipping_fee=quote["shipping_fee"],
                insurance_fee=quote["insurance_fee"],
                cod_fee=quote["cod_fee"],
                total_fee=quote["total_fee"],
                status="cho_lay_hang",
                payment_method=payment_method,
                payment_status="da_thanh_toan" if payment_method in ["vietqr", "vi_dien_tu"] else "chua_thanh_toan",
            )
            try:
                async with db.begin_nested():
                    db.add(candidate)
                    await db.flush()
                order = candidate
                break
            except IntegrityError as exc:
                if "order_code" not in str(exc.orig).lower():
                    raise
        if order is None:
            raise RuntimeError("Không thể tạo mã vận đơn duy nhất sau nhiều lần thử")

        # Add initial tracking event
        pay_note = (
            " Đã ghi nhận thanh toán cước qua VietQR."
            if payment_method == "vietqr"
            else (" Đã ghi nhận thanh toán cước qua Ví điện tử." if payment_method == "vi_dien_tu" else "")
        )
        tracking = OrderTracking(
            order_id=order.id,
            status="Đã tiếp nhận",
            location=pickup_address,
            note=f"Đơn hàng đã được tạo thành công trên hệ thống.{pay_note} Chờ shipper tiếp nhận.",
        )
        db.add(tracking)
        await db.commit()

    return {
        "order_code": order.order_code,
        "status": "cho_lay_hang",
        "status_display": "Chờ lấy hàng",
        "sender_name": order.sender_name,
        "sender_phone": mask_phone(order.sender_phone),
        "receiver_name": receiver_name,
        "receiver_phone": mask_phone(receiver_phone),
        "pickup_address": pickup_address,
        "delivery_address": delivery_address,
        "item_type": item_type,
        "service_name": quote["dich_vu_name"],
        "total_fee": quote["total_fee"],
        "cod_amount": cod_amount,
        "delivery_time": quote["delivery_time"],
        "payment_method": payment_method,
        "payment_status": order.payment_status,
    }


async def tra_cuu_don_hang(query: str) -> Dict[str, Any]:
    """Search order by order_code or phone number with masked personal data."""
    query_clean = query.strip()
    is_phone = bool(re.match(r"^0\d{9}$", query_clean.replace(" ", "")))

    async with async_session() as db:
        if is_phone:
            stmt = select(Order).where(
                (Order.receiver_phone == query_clean) | (Order.sender_phone == query_clean)
            ).order_by(Order.id.desc())
        else:
            stmt = select(Order).where(Order.order_code == query_clean.upper())

        result = await db.execute(stmt)
        order = result.scalars().first()

        if not order:
            return {"found": False, "message": f"Không tìm thấy đơn hàng với thông tin '{query_clean}'."}

        # Fetch tracking history
        trk_stmt = select(OrderTracking).where(OrderTracking.order_id == order.id).order_by(OrderTracking.created_at.asc())
        trk_result = await db.execute(trk_stmt)
        events = trk_result.scalars().all()

        timeline = [
            {
                "time": ev.created_at.strftime("%H:%M %d/%m/%Y"),
                "status": ev.status,
                "location": ev.location or "",
                "note": ev.note or "",
            }
            for ev in events
        ]

        if not timeline:
            timeline.append({
                "time": order.created_at.strftime("%H:%M %d/%m/%Y"),
                "status": "Tiếp nhận đơn",
                "location": order.pickup_address,
                "note": "Đơn hàng đã được ghi nhận trên hệ thống.",
            })

        status_text = {
            "cho_lay_hang": "Chờ lấy hàng",
            "dang_giao": "Đang giao hàng",
            "giao_thanh_cong": "Giao thành công",
            "da_huy": "Đã hủy",
        }.get(order.status, order.status)

        return {
            "found": True,
            "order_code": order.order_code,
            "status": order.status,
            "status_display": status_text,
            "sender_name": order.sender_name,
            "sender_phone": mask_phone(order.sender_phone),
            "receiver_name": order.receiver_name,
            "receiver_phone": mask_phone(order.receiver_phone),
            "pickup_address": order.pickup_address,
            "delivery_address": order.delivery_address,
            "item_type": order.item_type,
            "weight_kg": order.weight_kg,
            "service_type": order.service_type,
            "total_fee": int(order.total_fee),
            "cod_amount": int(order.cod_amount),
            "payment_method": order.payment_method,
            "payment_status": order.payment_status,
            "can_cancel": order.status in ["cho_xac_nhan", "cho_lay_hang"],
            "timeline": timeline,
        }


async def huy_don_hang(order_code: str, ly_do: str) -> Dict[str, Any]:
    """Cancel order only if it has not been picked up yet."""
    async with async_session() as db:
        stmt = select(Order).where(Order.order_code == order_code.upper())
        result = await db.execute(stmt)
        order = result.scalar_one_or_none()

        if not order:
            return {"success": False, "message": f"Không tìm thấy mã đơn {order_code}"}

        if order.status not in ["cho_xac_nhan", "cho_lay_hang"]:
            return {
                "success": False,
                "message": f"Đơn hàng {order_code} đang ở trạng thái '{order.status}' nên không thể hủy tự động. Vui lòng liên hệ nhân viên để được hỗ trợ.",
            }

        order.status = "da_huy"
        tracking = OrderTracking(
            order_id=order.id,
            status="Đã hủy đơn",
            location=order.pickup_address,
            note=f"Khách hàng yêu cầu hủy với lý do: {ly_do}",
        )
        db.add(tracking)
        await db.commit()

        return {
            "success": True,
            "order_code": order_code,
            "message": f"Đơn hàng {order_code} đã được hủy thành công.",
        }


async def tao_ticket_ho_tro(
    session_id: str,
    loai: str,
    noi_dung: str,
    so_dien_thoai: str,
    order_code: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a support ticket for complaints or human-agent requests."""
    ticket_code = _generate_ticket_code()
    async with async_session() as db:
        ticket = Ticket(
            ticket_code=ticket_code,
            session_id=session_id,
            order_code=order_code,
            ticket_type=loai,
            content=noi_dung,
            phone_number=so_dien_thoai,
            status="moi",
        )
        db.add(ticket)
        await db.commit()

    expected_time = "15-30 phút" if loai == "gap_nhan_vien" else "trong vòng 2-4 giờ làm việc"

    return {
        "success": True,
        "ticket_code": ticket_code,
        "ticket_type": loai,
        "order_code": order_code,
        "phone_masked": mask_phone(so_dien_thoai),
        "expected_response_time": expected_time,
        "message": f"Yêu cầu hỗ trợ mã {ticket_code} đã được tạo thành công! Nhân viên sẽ liên hệ qua số {mask_phone(so_dien_thoai)} {expected_time}.",
    }


async def tao_thanh_toan(order_code: str, phuong_thuc: str, amount: float) -> Dict[str, Any]:
    """Create a mock payment transaction (VietQR or E-Wallet)."""
    tx_code = f"PAY-{datetime.now().strftime('%y%m%d%H%M%S')}-{random.randint(100, 999)}"
    
    qr_data = None
    if phuong_thuc == "vietqr":
        # Realistic VietQR URL mock
        bank_id = "MB"
        account_no = "0988889999"
        account_name = "CONG TY GIAO HANG MAI"
        qr_data = (
            f"https://img.vietqr.io/image/{bank_id}-{account_no}-compact2.png"
            f"?amount={int(amount)}&addInfo={order_code}&accountName={account_name}"
        )
    elif phuong_thuc == "vi_dien_tu":
        qr_data = f"mock://wallet-pay?tx={tx_code}&amount={amount}&order={order_code}"

    async with async_session() as db:
        tx = PaymentTransaction(
            transaction_code=tx_code,
            order_code=order_code,
            method=phuong_thuc,
            amount=amount,
            status="cho_xu_ly",
            qr_data=qr_data,
        )
        db.add(tx)
        await db.commit()

    return {
        "transaction_code": tx_code,
        "order_code": order_code,
        "method": phuong_thuc,
        "amount": int(amount),
        "qr_data": qr_data,
        "expires_in_minutes": 15,
        "status": "cho_xu_ly",
    }


async def kiem_tra_thanh_toan(transaction_code: str, order_code: Optional[str] = None) -> Dict[str, Any]:
    """Check mock payment status, link real order_code, and confirm payment."""
    async with async_session() as db:
        stmt = select(PaymentTransaction).where(PaymentTransaction.transaction_code == transaction_code)
        result = await db.execute(stmt)
        tx = result.scalar_one_or_none()

        if not tx:
            return {"success": False, "status": "not_found", "message": "Không tìm thấy giao dịch"}

        # Link real GH-... order code when order is finalized after QR generation
        if order_code:
            tx.order_code = order_code
            if tx.qr_data and "MOCK-TEMP" in tx.qr_data:
                tx.qr_data = tx.qr_data.replace("MOCK-TEMP", order_code)

        tx.status = "thanh_cong"
        tx.confirmed_at = datetime.now()

        # Update order payment status
        target_order_code = order_code or tx.order_code
        order_stmt = select(Order).where(Order.order_code == target_order_code)
        order_res = await db.execute(order_stmt)
        order = order_res.scalar_one_or_none()
        if order:
            order.payment_status = "da_thanh_toan"

        await db.commit()

        return {
            "success": True,
            "status": "thanh_cong",
            "transaction_code": transaction_code,
            "order_code": tx.order_code,
            "message": "Hệ thống đã ghi nhận thanh toán thành công!",
        }
