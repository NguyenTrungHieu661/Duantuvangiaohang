"""FastAPI application for Mai – Vietnamese RAG & Conversational Memory Delivery Chatbot."""

import logging
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .admin import admin_router
from .chat.memory import ConversationMemory
from .chat.router import ChatRouter
from .config import settings
from .database import get_db, init_db
from .models import Message, Session as SessionModel
from .schemas import ChatRequest, ChatResponse, MessageOut, QuickQuoteRequest
from .security import check_rate_limit
from .tools import tinh_phi_ship

logging.basicConfig(
    level=settings.LOG_LEVEL,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("mai_chatbot")

router_instance = ChatRouter()


def _to_iso_utc(dt: Optional[datetime]) -> str:
    """Ensure SQLite naive UTC timestamps carry +00:00 so browser shows exact local time."""
    if dt is None:
        return datetime.now(timezone.utc).isoformat()
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).isoformat()
    return dt.isoformat()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: initialize DB on startup."""
    await init_db()
    logger.info("Database initialized successfully")
    yield


app = FastAPI(
    title="Mai - Chatbot Tư Vấn & Giao Hàng Thông Minh (RAG)",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin_router)


# ---------------------------------------------------------------------------
# Health & Knowledge Base Info
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "version": "2.0.0",
        "rag_documents": len(router_instance.rag.documents),
        "timestamp": datetime.now().isoformat(),
    }


@app.post("/api/quote/quick")
async def quick_quote_endpoint(payload: QuickQuoteRequest):
    """Instant shipping calculator across all 3 service tiers."""
    tiers = []
    errors = []
    for svc in ("tieu_chuan", "nhanh", "hoa_toc"):
        try:
            q = await tinh_phi_ship(
                tinh_di=payload.pickup_address,
                tinh_den=payload.delivery_address,
                can_nang_kg=payload.weight_kg,
                dich_vu=svc,
                bao_hiem=payload.needs_insurance,
                gia_tri_hang=payload.item_value,
                cod_amount=payload.cod_amount,
            )
            tiers.append(q)
        except ValueError as e:
            errors.append({"dich_vu": svc, "reason": str(e)})

    return {
        "pickup_address": payload.pickup_address,
        "delivery_address": payload.delivery_address,
        "weight_kg": payload.weight_kg,
        "tiers": tiers,
        "unavailable": errors,
    }


# ---------------------------------------------------------------------------
# Chat endpoint (Persistent RAG citations, interactive cards, and deep memory)
# ---------------------------------------------------------------------------

@app.post("/api/chat", response_model=ChatResponse, dependencies=[Depends(check_rate_limit)])
async def chat(request: ChatRequest, db: AsyncSession = Depends(get_db)):
    session_id = request.session_id or str(uuid.uuid4())

    result = await db.execute(
        select(SessionModel).where(SessionModel.id == session_id)
    )
    session = result.scalar_one_or_none()

    if not session:
        session = SessionModel(id=session_id)
        db.add(session)
        await db.flush()

    logger.info(f"[{session_id[:8]}] User: {request.message[:80]}")

    # Fetch prior history including persisted metadata (cards, RAG citations, categories)
    hist_result = await db.execute(
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.id.asc())
    )
    prior_rows = hist_result.scalars().all()
    history = [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "timestamp": m.created_at.isoformat() if m.created_at else None,
            "metadata_json": m.metadata_json or {},
        }
        for m in prior_rows
    ]

    # Save user message and commit to release DB lock before tool operations
    current_st = session.current_state or "IDLE"
    current_od = dict(session.order_data or {})
    user_msg = Message(
        session_id=session_id,
        role="user",
        content=request.message,
    )
    db.add(user_msg)
    await db.commit()
    await db.refresh(user_msg)

    # Route message with full conversation history memory
    response = await router_instance.route(
        session_id=session_id,
        message=request.message,
        current_state=current_st,
        order_data=current_od,
        history=history,
    )

    # Re-fetch session to update state & order_data
    result = await db.execute(
        select(SessionModel).where(SessionModel.id == session_id)
    )
    session = result.scalar_one_or_none()
    if not session:
        session = SessionModel(id=session_id)
        db.add(session)

    if response.get("new_state"):
        session.current_state = response["new_state"]
    if "order_data" in response:
        session.order_data = response["order_data"]

    final_state = session.current_state or "IDLE"
    final_od = session.order_data or {}

    attached_card = response.get("card")
    rag_sources = response.get("rag_sources") or []
    rag_category = response.get("rag_category")
    quick_replies = response.get("quick_replies") or []

    # Save bot messages WITH rich metadata on the last message of the turn
    messages_out: list[MessageOut] = []
    bot_texts = response["messages"]
    saved_bot_msgs: list[Message] = []

    for idx, msg_text in enumerate(bot_texts):
        is_last = idx == len(bot_texts) - 1
        logger.info(f"[{session_id[:8]}] Mai: {msg_text[:80]}")
        meta = {}
        if is_last:
            if attached_card:
                meta["card"] = attached_card
            if rag_sources:
                meta["rag_sources"] = rag_sources
            if rag_category:
                meta["rag_category"] = rag_category
            if quick_replies:
                meta["quick_replies"] = quick_replies
            if response.get("intent"):
                meta["intent"] = response["intent"]

        bot_msg = Message(
            session_id=session_id,
            role="assistant",
            content=msg_text,
            message_type="card" if (is_last and attached_card) else "text",
            metadata_json=meta or None,
        )
        db.add(bot_msg)
        saved_bot_msgs.append(bot_msg)

    await db.commit()
    for bm in saved_bot_msgs:
        await db.refresh(bm)

    for idx, bm in enumerate(saved_bot_msgs):
        is_last = idx == len(saved_bot_msgs) - 1
        messages_out.append(
            MessageOut(
                id=bm.id,
                role="assistant",
                content=bm.content,
                message_type=bm.message_type,
                timestamp=_to_iso_utc(bm.created_at),
                rag_sources=rag_sources if (is_last and rag_sources) else None,
            )
        )

    # Recompute live memory_summary including the newly completed turn!
    full_history = history + [
        {
            "id": user_msg.id,
            "role": "user",
            "content": request.message,
            "timestamp": user_msg.created_at.isoformat() if user_msg.created_at else None,
            "metadata_json": {},
        }
    ] + [
        {
            "id": bm.id,
            "role": "assistant",
            "content": bm.content,
            "timestamp": bm.created_at.isoformat() if bm.created_at else None,
            "metadata_json": bm.metadata_json or {},
        }
        for bm in saved_bot_msgs
    ]
    updated_ctx = ConversationMemory.extract_context_from_history(full_history, order_data=final_od)
    live_memory = ConversationMemory.build_memory_summary(
        updated_ctx, current_state=final_state, order_data=final_od
    )

    return ChatResponse(
        session_id=session_id,
        messages=messages_out,
        quick_replies=quick_replies,
        card=attached_card,
        rag_sources=rag_sources or None,
        current_state=final_state,
        memory_summary=live_memory,
    )


# ---------------------------------------------------------------------------
# Multi-Session Conversation History Management
# ---------------------------------------------------------------------------

@app.get("/api/chat/sessions")
async def list_chat_sessions(
    session_ids: Optional[str] = Query(default=None, description="Comma-separated session IDs owned by client"),
    limit: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Return rich summaries for the user's conversation sessions."""
    if session_ids:
        id_list = [s.strip() for s in session_ids.split(",") if s.strip()]
        if not id_list:
            return {"sessions": []}
        sess_stmt = (
            select(SessionModel)
            .where(SessionModel.id.in_(id_list))
            .order_by(SessionModel.updated_at.desc())
            .limit(limit)
        )
    else:
        sess_stmt = (
            select(SessionModel)
            .order_by(SessionModel.updated_at.desc())
            .limit(limit)
        )

    sess_res = await db.execute(sess_stmt)
    sessions = sess_res.scalars().all()

    summaries = []
    for s in sessions:
        m_res = await db.execute(
            select(Message)
            .where(Message.session_id == s.id)
            .order_by(Message.id.asc())
        )
        msgs = m_res.scalars().all()
        if not msgs:
            continue

        hist_dicts = [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "timestamp": m.created_at.isoformat() if m.created_at else None,
                "metadata_json": m.metadata_json or {},
            }
            for m in msgs
        ]
        ctx = ConversationMemory.extract_context_from_history(hist_dicts, order_data=s.order_data)
        sub_qs = ctx.get("substantive_questions", [])
        order_codes = ctx.get("order_codes", [])

        # Auto-generate an informative Vietnamese conversation title
        if order_codes:
            title = f"Đơn hàng {order_codes[-1]}"
        elif sub_qs:
            first_q = sub_qs[0].strip()
            title = first_q if len(first_q) <= 42 else first_q[:40].rstrip() + "…"
        else:
            title = "Cuộc trò chuyện mới"

        last_msg = msgs[-1].content.replace("**", "").strip()
        preview = last_msg if len(last_msg) <= 68 else last_msg[:65].rstrip() + "…"

        summaries.append(
            {
                "session_id": s.id,
                "title": title,
                "preview": preview,
                "current_state": s.current_state or "IDLE",
                "message_count": len(msgs),
                "question_count": len(sub_qs),
                "order_codes": order_codes,
                "customer_name": ctx.get("customer_name"),
                "updated_at": (s.updated_at or s.created_at).isoformat() if (s.updated_at or s.created_at) else None,
            }
        )

    return {"sessions": summaries}


@app.get("/api/chat/history")
async def get_chat_history(session_id: str, db: AsyncSession = Depends(get_db)):
    """Retrieve full persistent conversation history (including cards, RAG sources & memory)."""
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.id.asc())
    )
    messages = result.scalars().all()

    sess_res = await db.execute(
        select(SessionModel).where(SessionModel.id == session_id)
    )
    session = sess_res.scalar_one_or_none()
    current_state = session.current_state if session else "IDLE"
    order_data = (session.order_data or {}) if session else {}

    hist_dicts = [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "timestamp": m.created_at.isoformat() if m.created_at else None,
            "metadata_json": m.metadata_json or {},
        }
        for m in messages
    ]
    ctx = ConversationMemory.extract_context_from_history(hist_dicts, order_data=order_data)
    memory_summary = ConversationMemory.build_memory_summary(
        ctx, current_state=current_state, order_data=order_data
    )

    last_quick_replies = []
    for m in reversed(messages):
        if m.role == "assistant" and m.metadata_json and m.metadata_json.get("quick_replies"):
            last_quick_replies = m.metadata_json["quick_replies"]
            break

    return {
        "session_id": session_id,
        "current_state": current_state,
        "quick_replies": last_quick_replies,
        "memory_summary": memory_summary,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "timestamp": _to_iso_utc(m.created_at),
                "card": (m.metadata_json or {}).get("card"),
                "rag_sources": (m.metadata_json or {}).get("rag_sources"),
            }
            for m in messages
        ],
    }


@app.delete("/api/chat/history")
async def clear_chat_history(
    session_id: str,
    delete_session: bool = Query(default=False, description="Also remove session entry from history list"),
    db: AsyncSession = Depends(get_db),
):
    """Clear conversation history when user explicitly resets or deletes a session."""
    await db.execute(delete(Message).where(Message.session_id == session_id))
    if delete_session:
        await db.execute(delete(SessionModel).where(SessionModel.id == session_id))
    else:
        sess_res = await db.execute(
            select(SessionModel).where(SessionModel.id == session_id)
        )
        session = sess_res.scalar_one_or_none()
        if session:
            session.current_state = "IDLE"
            session.order_data = {}
    await db.commit()
    return {"status": "cleared", "session_id": session_id}


@app.delete("/api/chat/sessions")
async def delete_chat_sessions(
    session_ids: Optional[str] = Query(default=None, description="Comma-separated session IDs to delete; omit to delete all"),
    db: AsyncSession = Depends(get_db),
):
    """Delete multiple or all chat sessions for history cleanup."""
    if session_ids:
        id_list = [s.strip() for s in session_ids.split(",") if s.strip()]
        if id_list:
            await db.execute(delete(Message).where(Message.session_id.in_(id_list)))
            await db.execute(delete(SessionModel).where(SessionModel.id.in_(id_list)))
            await db.commit()
        return {"status": "deleted", "count": len(id_list)}
    else:
        await db.execute(delete(Message))
        await db.execute(delete(SessionModel))
        await db.commit()
        return {"status": "deleted_all"}


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    await websocket.accept()
    session_id = str(uuid.uuid4())
    ws_history = []
    ws_state = "IDLE"
    ws_order_data = {}

    try:
        welcome = router_instance._handle_greeting(session_id)
        await websocket.send_json(
            {
                "session_id": session_id,
                "messages": [
                    {"role": "assistant", "content": m, "message_type": "text"}
                    for m in welcome["messages"]
                ],
                "quick_replies": welcome.get("quick_replies", []),
            }
        )

        while True:
            data = await websocket.receive_text()
            response = await router_instance.route(
                session_id, data, ws_state, order_data=ws_order_data, history=ws_history
            )
            if response.get("new_state"):
                ws_state = response["new_state"]
            if "order_data" in response:
                ws_order_data = response["order_data"] or {}
            ws_history.append({"role": "user", "content": data})
            for m in response["messages"]:
                ws_history.append({"role": "assistant", "content": m})

            await websocket.send_json(
                {
                    "session_id": session_id,
                    "messages": [
                        {"role": "assistant", "content": m, "message_type": "text"}
                        for m in response["messages"]
                    ],
                    "quick_replies": response.get("quick_replies", []),
                    "card": response.get("card"),
                    "rag_sources": response.get("rag_sources", []),
                }
            )
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: {session_id[:8]}")


# ---------------------------------------------------------------------------
# Serve Frontend Static Assets & PWA
# ---------------------------------------------------------------------------

dist_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist"

if dist_dir.exists():
    app.mount("/assets", StaticFiles(directory=dist_dir / "assets"), name="assets")

    @app.get("/manifest.json")
    async def manifest():
        return FileResponse(dist_dir / "manifest.json")

    @app.get("/sw.js")
    async def service_worker():
        return FileResponse(
            dist_dir / "sw.js",
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )

    @app.get("/logo.svg")
    async def logo():
        return FileResponse(dist_dir / "logo.svg")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = dist_dir / full_path
        if file_path.exists() and file_path.is_file():
            headers = (
                {"Cache-Control": "no-cache, no-store, must-revalidate"}
                if file_path.name == "index.html"
                else {}
            )
            return FileResponse(file_path, headers=headers)
        return FileResponse(
            dist_dir / "index.html",
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )
