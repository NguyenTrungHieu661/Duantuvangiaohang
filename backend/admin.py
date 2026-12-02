"""Admin Dashboard and Management Endpoints."""

from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from .database import get_db
from .models import Message, Order, Session as SessionModel, Ticket
from .security import verify_admin_auth

admin_router = APIRouter(prefix="/admin", dependencies=[Depends(verify_admin_auth)])


@admin_router.get("", response_class=HTMLResponse)
async def admin_dashboard_html(db: AsyncSession = Depends(get_db)):
    """Render a mobile & desktop responsive Admin Portal."""
    # Fetch recent stats
    order_res = await db.execute(select(Order).order_by(desc(Order.id)).limit(20))
    orders = order_res.scalars().all()

    ticket_res = await db.execute(select(Ticket).order_by(desc(Ticket.id)).limit(20))
    tickets = ticket_res.scalars().all()

    session_res = await db.execute(select(SessionModel).order_by(desc(SessionModel.created_at)).limit(20))
    sessions = session_res.scalars().all()

    admin_css = """
    body { margin: 0; font-family: 'Segoe UI', system-ui, -apple-system, sans-serif; background: #0f172a; color: #f1f5f9; }
    .max-w-6xl { max-width: 72rem; margin: 0 auto; padding: 1.5rem; }
    header { display: flex; justify-content: space-between; align-items: center; padding-bottom: 1.25rem; border-bottom: 1px solid #1e293b; }
    h1 { margin: 0; font-size: 1.5rem; color: #f97316; }
    h2 { margin: 0 0 1rem 0; font-size: 1.1rem; color: #fff; display: flex; justify-content: space-between; align-items: center; }
    p { margin: 0.25rem 0 0 0; color: #94a3b8; font-size: 0.875rem; }
    a { text-decoration: none; background: #ea580c; color: #fff; padding: 0.55rem 1rem; border-radius: 0.75rem; font-weight: 600; font-size: 0.85rem; }
    .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1rem; margin: 1.5rem 0; }
    .bg-slate-800 { background: #1e293b; border: 1px solid #334155; border-radius: 1rem; padding: 1.15rem; }
    section.bg-slate-800 { margin: 1.5rem 0; padding: 1.25rem; }
    .text-2xl { font-size: 1.65rem; font-weight: 700; margin-top: 0.35rem; }
    .text-orange-400 { color: #fb923c; }
    .text-amber-400 { color: #fbbf24; }
    .text-green-400 { color: #4ade80; }
    .text-slate-400 { color: #94a3b8; font-size: 0.75rem; text-transform: uppercase; font-weight: 600; }
    table { width: 100%; border-collapse: collapse; font-size: 0.85rem; color: #cbd5e1; }
    thead { background: #0f172a; color: #94a3b8; font-size: 0.75rem; text-transform: uppercase; border-bottom: 1px solid #334155; }
    th, td { padding: 0.7rem 0.75rem; text-align: left; border-bottom: 1px solid rgba(51,65,85,0.55); }
    .font-mono { font-family: Consolas, monospace; font-weight: 700; }
    .rounded { padding: 0.15rem 0.5rem; border-radius: 0.35rem; font-size: 0.75rem; font-weight: 600; background: rgba(30,64,175,0.35); color: #93c5fd; }
    """

    html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Mai Delivery - Quản Trị Hệ Thống</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <style>{admin_css}</style>
</head>
<body class="bg-slate-900 text-slate-100 min-h-screen">
  <div class="max-w-6xl mx-auto p-4 sm:p-6">
    <!-- Header -->
    <header class="flex flex-col sm:flex-row justify-between items-start sm:items-center pb-6 border-b border-slate-800 gap-4">
      <div>
        <h1 class="text-2xl font-bold text-orange-500 flex items-center gap-2">
          🚚 Mai Delivery - Admin Portal
        </h1>
        <p class="text-slate-400 text-sm mt-1">Giám sát hội thoại, quản lý đơn hàng & ticket hỗ trợ</p>
      </div>
      <div class="flex items-center gap-3">
        <a href="/" target="_blank" class="px-4 py-2 bg-orange-600 hover:bg-orange-700 text-white text-sm font-semibold rounded-xl transition">
          Mở Chat Khách Hàng ↗
        </a>
      </div>
    </header>

    <!-- Stats Grid -->
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-4 my-6">
      <div class="bg-slate-800 p-4 rounded-2xl border border-slate-700">
        <div class="text-slate-400 text-xs font-semibold uppercase">Tổng Phiên Chat</div>
        <div class="text-2xl font-bold text-white mt-1">{len(sessions)}</div>
      </div>
      <div class="bg-slate-800 p-4 rounded-2xl border border-slate-700">
        <div class="text-slate-400 text-xs font-semibold uppercase">Đơn Hàng Gần Đây</div>
        <div class="text-2xl font-bold text-orange-400 mt-1">{len(orders)}</div>
      </div>
      <div class="bg-slate-800 p-4 rounded-2xl border border-slate-700">
        <div class="text-slate-400 text-xs font-semibold uppercase">Ticket Khiếu Nại / Hỗ Trợ</div>
        <div class="text-2xl font-bold text-amber-400 mt-1">{len(tickets)}</div>
      </div>
    </div>

    <!-- Tickets Section -->
    <section class="bg-slate-800 rounded-2xl border border-slate-700 p-5 my-6">
      <h2 class="text-lg font-bold text-white mb-4 flex items-center justify-between">
        <span>🎟️ Danh Sách Ticket Hỗ Trợ</span>
        <span class="text-xs text-slate-400 font-normal">Mới nhất</span>
      </h2>
      <div class="overflow-x-auto">
        <table class="w-full text-left text-sm text-slate-300">
          <thead class="text-xs text-slate-400 uppercase bg-slate-900/60 border-b border-slate-700">
            <tr>
              <th class="p-3">Mã Ticket</th>
              <th class="p-3">Loại</th>
              <th class="p-3">Số Điện Thoại</th>
              <th class="p-3">Nội Dung</th>
              <th class="p-3">Trạng Thái</th>
              <th class="p-3">Thời Gian</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-700/60">
            {''.join([f'''
            <tr class="hover:bg-slate-750">
              <td class="p-3 font-mono font-bold text-orange-400">{t.ticket_code}</td>
              <td class="p-3"><span class="px-2 py-0.5 rounded text-xs {'bg-red-900/60 text-red-300' if t.ticket_type == 'khieu_nai' else 'bg-blue-900/60 text-blue-300'}">{t.ticket_type}</span></td>
              <td class="p-3 font-mono">{t.phone_number}</td>
              <td class="p-3 max-w-xs truncate" title="{t.content}">{t.content}</td>
              <td class="p-3"><span class="px-2 py-0.5 rounded text-xs bg-amber-900/60 text-amber-300">{t.status}</span></td>
              <td class="p-3 text-xs text-slate-400">{t.created_at.strftime('%H:%M %d/%m')}</td>
            </tr>
            ''' for t in tickets]) if tickets else '<tr><td colspan="6" class="p-4 text-center text-slate-500">Chưa có ticket nào</td></tr>'}
          </tbody>
        </table>
      </div>
    </section>

    <!-- Orders Section -->
    <section class="bg-slate-800 rounded-2xl border border-slate-700 p-5 my-6">
      <h2 class="text-lg font-bold text-white mb-4">📦 Đơn Hàng Vận Chuyển</h2>
      <div class="overflow-x-auto">
        <table class="w-full text-left text-sm text-slate-300">
          <thead class="text-xs text-slate-400 uppercase bg-slate-900/60 border-b border-slate-700">
            <tr>
              <th class="p-3">Mã Đơn</th>
              <th class="p-3">Người Nhận</th>
              <th class="p-3">Lộ Trình</th>
              <th class="p-3">Cước Phí</th>
              <th class="p-3">Thanh Toán</th>
              <th class="p-3">Trạng Thái</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-700/60">
            {''.join([f'''
            <tr class="hover:bg-slate-750">
              <td class="p-3 font-mono font-bold text-orange-400">{o.order_code}</td>
              <td class="p-3">{o.receiver_name} <br><span class="text-xs text-slate-400 font-mono">{o.receiver_phone}</span></td>
              <td class="p-3 text-xs max-w-xs truncate">{o.pickup_address} → {o.delivery_address}</td>
              <td class="p-3 font-semibold text-orange-400">{int(o.total_fee):,}đ</td>
              <td class="p-3 text-xs">{o.payment_method} ({o.payment_status})</td>
              <td class="p-3"><span class="px-2 py-0.5 rounded text-xs bg-green-900/60 text-green-300">{o.status}</span></td>
            </tr>
            ''' for o in orders]) if orders else '<tr><td colspan="6" class="p-4 text-center text-slate-500">Chưa có đơn hàng nào</td></tr>'}
          </tbody>
        </table>
      </div>
    </section>

    <!-- Sessions Section -->
    <section class="bg-slate-800 rounded-2xl border border-slate-700 p-5 my-6">
      <h2 class="text-lg font-bold text-white mb-4">💬 Lịch Sử Phiên Hội Thoại</h2>
      <div class="space-y-3">
        {''.join([f'''
        <div class="p-3 rounded-xl bg-slate-900/60 border border-slate-700/80 flex justify-between items-center text-xs">
          <div>
            <span class="font-mono text-slate-300 font-semibold">{s.id[:18]}...</span>
            <span class="ml-2 px-2 py-0.5 rounded bg-slate-800 text-orange-400">State: {s.current_state}</span>
          </div>
          <div class="text-slate-400">{s.created_at.strftime('%H:%M:%S %d/%m/%Y')}</div>
        </div>
        ''' for s in sessions]) if sessions else '<div class="text-slate-500 text-center py-4">Chưa có phiên chat nào</div>'}
      </div>
    </section>
  </div>
</body>
</html>"""
    return HTMLResponse(content=html)


@admin_router.get("/tickets")
async def list_tickets(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Ticket).order_by(desc(Ticket.id)))
    return result.scalars().all()


@admin_router.get("/orders")
async def list_orders(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Order).order_by(desc(Order.id)))
    return result.scalars().all()


@admin_router.get("/conversations")
async def list_conversations(session_id: Optional[str] = None, db: AsyncSession = Depends(get_db)):
    if session_id:
        msg_res = await db.execute(
            select(Message).where(Message.session_id == session_id).order_by(Message.id.asc())
        )
        return msg_res.scalars().all()
    else:
        sess_res = await db.execute(select(SessionModel).order_by(desc(SessionModel.created_at)))
        return sess_res.scalars().all()

