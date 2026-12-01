from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from app.db.models import OrderStatus, LedgerType


class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    phone: Optional[str] = None
    language_preference: str = "hinglish"
    credit_limit: float = Field(50000.0, ge=0)
    address: Optional[str] = None


class CustomerOut(BaseModel):
    id: str
    name: str
    phone: Optional[str] = None
    language_preference: str
    credit_limit: float
    credit_used: float
    credit_available: float
    address: Optional[str] = None
    is_active: bool

    class Config:
        from_attributes = True

    @classmethod
    def from_orm_customer(cls, c):
        return cls(
            id=c.id,
            name=c.name,
            phone=c.phone,
            language_preference=c.language_preference,
            credit_limit=c.credit_limit,
            credit_used=c.credit_used,
            credit_available=c.credit_available,
            address=c.address,
            is_active=c.is_active,
        )


class InventoryOut(BaseModel):
    id: str
    sku: str
    name: str
    unit: str
    quantity_in_stock: int
    price_per_unit: float
    reorder_level: int
    is_active: bool

    class Config:
        from_attributes = True


class OrderOut(BaseModel):
    id: str
    transaction_id: str
    idempotency_key: str
    customer_id: str
    customer_name: Optional[str] = None
    sku: str
    quantity: int
    unit_price: float
    total_amount: float
    status: OrderStatus
    is_credit: bool
    session_id: Optional[str] = None
    approval_notes: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    confirmed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class LedgerEntryOut(BaseModel):
    id: str
    customer_id: str
    order_id: Optional[str] = None
    entry_type: LedgerType
    amount: float
    description: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class AuditLogOut(BaseModel):
    id: str
    event_type: str
    entity_type: Optional[str] = None
    entity_id: Optional[str] = None
    old_state: Optional[str] = None
    new_state: Optional[str] = None
    performed_by: str
    session_id: Optional[str] = None
    details: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class TelemetrySessionOut(BaseModel):
    session_id: str
    language_mode: str
    audio_input_seconds: float
    audio_output_seconds: float
    tool_call_count: int
    orders_completed: int
    orders_failed: int
    orders_abandoned: int
    estimated_cost_usd: float
    total_turn_latency_ms: float
    total_backend_latency_ms: float
    turn_count: int
    avg_turn_latency_ms: float = 0.0
    avg_backend_latency_ms: float = 0.0
    started_at: datetime
    last_active_at: datetime

    class Config:
        from_attributes = True


class HITLApprovalRequest(BaseModel):
    action: str = Field(..., description="approve | reject | modify")
    new_quantity: Optional[int] = None
    notes: Optional[str] = None


class DashboardData(BaseModel):
    customers: List[CustomerOut]
    inventory: List[InventoryOut]
    orders: List[OrderOut]
    pending_approvals: List[OrderOut]
    audit_logs: List[AuditLogOut]
    telemetry: Optional[TelemetrySessionOut] = None
