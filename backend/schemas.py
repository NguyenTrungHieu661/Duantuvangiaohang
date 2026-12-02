"""Pydantic schemas for API request / response validation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Chat & RAG Memory Schemas
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str


class MessageOut(BaseModel):
    id: Optional[int] = None
    role: str
    content: str
    message_type: str = "text"
    timestamp: str
    rag_sources: Optional[List[Dict[str, Any]]] = None


class ChatResponse(BaseModel):
    session_id: str
    messages: list[MessageOut]
    quick_replies: Optional[list[str]] = None
    card: Optional[dict] = None
    rag_sources: Optional[List[Dict[str, Any]]] = None
    current_state: str = "IDLE"
    memory_summary: Optional[Dict[str, Any]] = None


class QuickQuoteRequest(BaseModel):
    pickup_address: str
    delivery_address: str
    weight_kg: float = Field(gt=0, le=30)
    needs_insurance: bool = False
    item_value: float = Field(default=0, ge=0)
    cod_amount: float = Field(default=0, ge=0, le=20000000)


# ---------------------------------------------------------------------------
# Order helpers
# ---------------------------------------------------------------------------

class OrderSummary(BaseModel):
    """Summary card shown when an order is created or looked up."""
    order_code: str
    sender_name: str
    sender_phone: str
    pickup_address: str
    receiver_name: str
    receiver_phone: str
    delivery_address: str
    item_type: str
    weight_kg: float
    service_type: str
    shipping_fee: float
    insurance_fee: float = 0
    cod_amount: float = 0
    cod_fee: float = 0
    total_fee: float
    status: str


class QuoteCard(BaseModel):
    """Shipping fee quote card."""
    service_type: str
    weight_kg: float
    from_area: str
    to_area: str
    shipping_fee: float
    insurance_fee: float = 0
    cod_fee: float = 0
    total_fee: float
    estimated_days: str


# ---------------------------------------------------------------------------
# Payment
# ---------------------------------------------------------------------------

class PaymentCard(BaseModel):
    """Payment information card."""
    order_code: str
    total_fee: float
    payment_method: str
    payment_status: str


class QRPaymentCard(BaseModel):
    """QR code payment card for bank transfer."""
    order_code: str
    amount: float
    bank_name: str = "Vietcombank"
    account_number: str = "1234567890"
    account_name: str = "CONG TY GIAO HANG"
    transfer_content: str
    qr_data: Optional[str] = None


# ---------------------------------------------------------------------------
# Tracking
# ---------------------------------------------------------------------------

class TrackingEvent(BaseModel):
    status: str
    location: Optional[str] = None
    note: Optional[str] = None
    timestamp: str


class TrackingCard(BaseModel):
    """Order tracking card."""
    order_code: str
    current_status: str
    events: list[TrackingEvent] = Field(default_factory=list)
