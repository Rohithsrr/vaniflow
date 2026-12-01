from sqlalchemy import (
    Column, String, Float, Integer, DateTime, Text, Enum as SAEnum,
    ForeignKey, UniqueConstraint, Boolean
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base
import enum
import uuid


def new_uuid():
    return str(uuid.uuid4())


class OrderStatus(str, enum.Enum):
    PENDING_CONFIRMATION = "PENDING_CONFIRMATION"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"
    REVERSED = "REVERSED"


class LedgerType(str, enum.Enum):
    DEBIT = "DEBIT"
    CREDIT = "CREDIT"
    REVERSAL = "REVERSAL"


class Customer(Base):
    __tablename__ = "customers"

    id = Column(String, primary_key=True, default=new_uuid)
    name = Column(String(200), nullable=False, index=True)
    phone = Column(String(20), unique=True)
    language_preference = Column(String(20), default="hinglish")
    credit_limit = Column(Float, default=50000.0)
    credit_used = Column(Float, default=0.0)
    address = Column(Text)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    orders = relationship("Order", back_populates="customer")
    ledger_entries = relationship("LedgerEntry", back_populates="customer")

    @property
    def credit_available(self) -> float:
        return self.credit_limit - self.credit_used


class InventoryItem(Base):
    __tablename__ = "inventory"

    id = Column(String, primary_key=True, default=new_uuid)
    sku = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    unit = Column(String(30), default="unit")
    quantity_in_stock = Column(Integer, default=0)
    price_per_unit = Column(Float, nullable=False)
    reorder_level = Column(Integer, default=10)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Order(Base):
    __tablename__ = "orders"

    id = Column(String, primary_key=True, default=new_uuid)
    transaction_id = Column(String(100), unique=True, default=new_uuid)
    idempotency_key = Column(String(200), unique=True, nullable=False, index=True)
    customer_id = Column(String, ForeignKey("customers.id"), nullable=False)
    sku = Column(String(50), ForeignKey("inventory.sku"), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    total_amount = Column(Float, nullable=False)
    status = Column(SAEnum(OrderStatus), default=OrderStatus.PENDING_CONFIRMATION, nullable=False)
    is_credit = Column(Boolean, default=False)
    session_id = Column(String(100))
    approval_notes = Column(Text)
    reversal_of_order_id = Column(String, ForeignKey("orders.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    confirmed_at = Column(DateTime(timezone=True), nullable=True)

    customer = relationship("Customer", back_populates="orders")
    ledger_entries = relationship("LedgerEntry", back_populates="order")

    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_order_idempotency_key"),
    )


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id = Column(String, primary_key=True, default=new_uuid)
    customer_id = Column(String, ForeignKey("customers.id"), nullable=False)
    order_id = Column(String, ForeignKey("orders.id"), nullable=True)
    entry_type = Column(SAEnum(LedgerType), nullable=False)
    amount = Column(Float, nullable=False)
    description = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    customer = relationship("Customer", back_populates="ledger_entries")
    order = relationship("Order", back_populates="ledger_entries")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String, primary_key=True, default=new_uuid)
    event_type = Column(String(100), nullable=False)
    entity_type = Column(String(50))
    entity_id = Column(String(100))
    old_state = Column(Text)
    new_state = Column(Text)
    performed_by = Column(String(100), default="system")
    session_id = Column(String(100))
    details = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TelemetrySession(Base):
    __tablename__ = "telemetry_sessions"

    id = Column(String, primary_key=True, default=new_uuid)
    session_id = Column(String(100), unique=True, nullable=False)
    language_mode = Column(String(30), default="auto")
    audio_input_seconds = Column(Float, default=0.0)
    audio_output_seconds = Column(Float, default=0.0)
    tool_call_count = Column(Integer, default=0)
    orders_completed = Column(Integer, default=0)
    orders_failed = Column(Integer, default=0)
    orders_abandoned = Column(Integer, default=0)
    estimated_cost_usd = Column(Float, default=0.0)
    total_turn_latency_ms = Column(Float, default=0.0)
    total_backend_latency_ms = Column(Float, default=0.0)
    turn_count = Column(Integer, default=0)
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    last_active_at = Column(DateTime(timezone=True), server_default=func.now())
    ended_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, default=True)
