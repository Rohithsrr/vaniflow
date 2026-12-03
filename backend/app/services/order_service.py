"""
VaniFlow Order Service - Deterministic business logic.
Gemini Live API NEVER writes to DB or decides policy.
All decisions happen here.
"""
import uuid
import json
import logging
import time
from datetime import datetime, timezone
from typing import Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.db.models import (
    Customer, InventoryItem, Order, LedgerEntry, AuditLog,
    OrderStatus, LedgerType
)

logger = logging.getLogger(__name__)


def new_uuid() -> str:
    return str(uuid.uuid4())


class PolicyViolation(Exception):
    """Raised when a policy rule is violated (credit limit, stock, etc.)"""
    def __init__(self, code: str, message: str, data: Optional[Dict[str, Any]] = None):
        self.code = code
        self.message = message
        self.data = data or {}
        super().__init__(message)


class OrderService:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_customer(
        self,
        name: str,
        phone: Optional[str] = None,
        language_preference: str = "hinglish",
        credit_limit: float = 50000.0,
        address: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a new kirana customer deterministically."""
        start = time.monotonic()
        clean_name = name.strip()
        if not clean_name:
            return {"status": "ERROR", "error": "Customer name is required"}

        if phone:
            existing = await self.db.execute(select(Customer).where(Customer.phone == phone.strip()))
            if existing.scalar_one_or_none():
                return {"status": "ERROR", "error": f"Customer with phone {phone} already exists"}

        customer = Customer(
            id=new_uuid(),
            name=clean_name,
            phone=phone.strip() if phone else None,
            language_preference=language_preference,
            credit_limit=credit_limit,
            credit_used=0.0,
            address=address,
        )
        self.db.add(customer)
        self.db.add(AuditLog(
            event_type="CUSTOMER_CREATED",
            entity_type="customer",
            entity_id=customer.id,
            new_state=json.dumps({"name": clean_name, "credit_limit": credit_limit}),
            details=f"New customer created: {clean_name} (Credit limit: ₹{credit_limit:,.0f})",
        ))
        await self.db.commit()
        await self.db.refresh(customer)

        return {
            "status": "CREATED",
            "id": customer.id,
            "name": customer.name,
            "phone": customer.phone,
            "language_preference": customer.language_preference,
            "credit_limit": customer.credit_limit,
            "credit_used": customer.credit_used,
            "credit_available": customer.credit_available,
            "latency_ms": round((time.monotonic() - start) * 1000, 2),
        }

    async def lookup_customer(self, name: str) -> Dict[str, Any]:
        """Fuzzy lookup customer by name."""
        start = time.monotonic()

        result = await self.db.execute(
            select(Customer).where(
                Customer.is_active == True,
                func.lower(Customer.name).contains(name.lower().strip())
            ).limit(5)
        )
        customers = result.scalars().all()
        latency_ms = (time.monotonic() - start) * 1000

        if not customers:
            return {
                "found": False,
                "query": name,
                "latency_ms": round(latency_ms, 2),
                "results": []
            }

        return {
            "found": True,
            "query": name,
            "latency_ms": round(latency_ms, 2),
            "results": [
                {
                    "id": c.id,
                    "name": c.name,
                    "phone": c.phone,
                    "language_preference": c.language_preference,
                    "credit_limit": c.credit_limit,
                    "credit_used": c.credit_used,
                    "credit_available": c.credit_limit - c.credit_used,
                    "address": c.address,
                }
                for c in customers
            ]
        }

    async def check_inventory(self, sku: str, quantity: int) -> Dict[str, Any]:
        """Check if requested inventory is available."""
        start = time.monotonic()

        result = await self.db.execute(
            select(InventoryItem).where(
                InventoryItem.sku == sku,
                InventoryItem.is_active == True
            )
        )
        item = result.scalar_one_or_none()
        latency_ms = (time.monotonic() - start) * 1000

        if not item:
            return {
                "available": False,
                "sku": sku,
                "requested_quantity": quantity,
                "latency_ms": round(latency_ms, 2),
                "error": "SKU not found",
            }

        sufficient = item.quantity_in_stock >= quantity
        return {
            "available": sufficient,
            "sku": sku,
            "name": item.name,
            "unit": item.unit,
            "requested_quantity": quantity,
            "in_stock": item.quantity_in_stock,
            "price_per_unit": item.price_per_unit,
            "total_amount": item.price_per_unit * quantity,
            "low_stock": item.quantity_in_stock <= item.reorder_level,
            "latency_ms": round(latency_ms, 2),
        }

    async def create_pending_order(
        self,
        customer_id: str,
        sku: str,
        quantity: int,
        is_credit: bool,
        session_id: str,
        idempotency_key: Optional[str] = None,
        is_ambiguous: bool = False,
        ambiguity_reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create a pending order with full validation:
        1. Idempotency check
        2. Customer lookup
        3. Inventory check
        4. Audio confidence / ambiguity check
        5. Credit limit check
        Returns order data + policy result.
        """
        start = time.monotonic()

        if not idempotency_key:
            idempotency_key = f"{session_id}:{customer_id}:{sku}:{quantity}"

        trace_steps = []

        # --- Step 1: Idempotency Check ---
        step_start = time.monotonic()
        existing = await self.db.execute(
            select(Order).where(Order.idempotency_key == idempotency_key)
        )
        existing_order = existing.scalar_one_or_none()
        trace_steps.append({
            "step": "IDEMPOTENCY_CHECK",
            "result": "DUPLICATE_DETECTED" if existing_order else "PASS",
            "idempotency_key": idempotency_key,
            "latency_ms": round((time.monotonic() - step_start) * 1000, 2),
        })

        if existing_order:
            return {
                "status": "DUPLICATE",
                "message": "Idempotency key already exists - returning existing order",
                "order_id": existing_order.id,
                "transaction_id": existing_order.transaction_id,
                "idempotency_key": idempotency_key,
                "order_status": existing_order.status.value,
                "trace": trace_steps,
            }

        # --- Step 2: Customer Lookup ---
        step_start = time.monotonic()
        cust_result = await self.db.execute(
            select(Customer).where(Customer.id == customer_id, Customer.is_active == True)
        )
        customer = cust_result.scalar_one_or_none()
        trace_steps.append({
            "step": "CUSTOMER_LOOKUP",
            "result": "PASS" if customer else "FAIL",
            "customer_name": customer.name if customer else None,
            "latency_ms": round((time.monotonic() - step_start) * 1000, 2),
        })

        if not customer:
            return {"status": "ERROR", "error": "Customer not found", "trace": trace_steps}

        # --- Step 3: Stock Check ---
        step_start = time.monotonic()
        inv_result = await self.db.execute(
            select(InventoryItem).where(InventoryItem.sku == sku, InventoryItem.is_active == True)
        )
        item = inv_result.scalar_one_or_none()
        sufficient_stock = bool(item and item.quantity_in_stock >= quantity)
        trace_steps.append({
            "step": "STOCK_CHECK",
            "result": "PASS" if sufficient_stock else "FAIL",
            "sku": sku,
            "requested": quantity,
            "available": item.quantity_in_stock if item else 0,
            "latency_ms": round((time.monotonic() - step_start) * 1000, 2),
        })

        if not item:
            return {"status": "ERROR", "error": f"SKU {sku} not found", "trace": trace_steps}

        if not sufficient_stock:
            return {
                "status": "ERROR",
                "error": f"Insufficient stock. Requested: {quantity}, Available: {item.quantity_in_stock}",
                "trace": trace_steps
            }

        total_amount = item.price_per_unit * quantity

        # --- Step 4: Audio Confidence / Ambiguity Check ---
        step_start = time.monotonic()
        trace_steps.append({
            "step": "AUDIO_CONFIDENCE_CHECK",
            "result": "PAUSED_FOR_HITL" if is_ambiguous else "PASS",
            "reason": ambiguity_reason if is_ambiguous else None,
            "latency_ms": round((time.monotonic() - step_start) * 1000, 2),
        })

        # --- Step 5: Credit Limit Check ---
        step_start = time.monotonic()
        credit_available = customer.credit_limit - customer.credit_used
        credit_ok = (not is_credit) or (credit_available >= total_amount)
        trace_steps.append({
            "step": "CREDIT_LIMIT_CHECK",
            "result": "PASS" if credit_ok else "PAUSED_FOR_HITL",
            "credit_limit": customer.credit_limit,
            "credit_used": customer.credit_used,
            "credit_available": credit_available,
            "order_amount": total_amount,
            "shortfall": max(0, total_amount - credit_available) if is_credit else 0,
            "latency_ms": round((time.monotonic() - step_start) * 1000, 2),
        })

        needs_hitl = (not credit_ok) or is_ambiguous
        order_status = OrderStatus.PENDING_APPROVAL if needs_hitl else OrderStatus.PENDING_CONFIRMATION
        hitl_reason = (
            "AMBIGUOUS_AUDIO" if (is_ambiguous and credit_ok)
            else "CREDIT_LIMIT_BREACH" if (not credit_ok)
            else None
        )

        # Supersede any unconfirmed pending order for the same (session, customer, sku)
        # so spoken quantity corrections (e.g. 10 -> 15 crates) don't leave stale duplicates in HITL.
        stale_res = await self.db.execute(
            select(Order).where(
                Order.session_id == session_id,
                Order.customer_id == customer.id,
                Order.sku == sku,
                Order.status.in_([OrderStatus.PENDING_CONFIRMATION, OrderStatus.PENDING_APPROVAL]),
            )
        )
        for stale_order in stale_res.scalars().all():
            old_stale_status = stale_order.status.value
            stale_order.status = OrderStatus.REJECTED
            stale_order.approval_notes = f"Superseded by updated order ({quantity} x {sku})"
            self.db.add(AuditLog(
                event_type="ORDER_SUPERSEDED",
                entity_type="order",
                entity_id=stale_order.id,
                old_state=json.dumps({"status": old_stale_status, "quantity": stale_order.quantity}),
                new_state=json.dumps({"status": OrderStatus.REJECTED.value, "superseded_by_qty": quantity}),
                session_id=session_id,
                details=f"Superseded previous pending order ({stale_order.quantity}x{sku}) with updated quantity {quantity}",
            ))

        order = Order(
            id=new_uuid(),
            transaction_id=new_uuid(),
            idempotency_key=idempotency_key,
            customer_id=customer.id,
            sku=sku,
            quantity=quantity,
            unit_price=item.price_per_unit,
            total_amount=total_amount,
            status=order_status,
            is_credit=is_credit,
            session_id=session_id,
            approval_notes=ambiguity_reason if is_ambiguous else None,
        )
        self.db.add(order)

        audit = AuditLog(
            event_type="ORDER_CREATED",
            entity_type="order",
            entity_id=order.id,
            new_state=json.dumps({
                "status": order_status.value,
                "customer": customer.name,
                "sku": sku,
                "quantity": quantity,
                "total_amount": total_amount,
            }),
            session_id=session_id,
            details=f"Order created for {customer.name} - {quantity}x{sku} ₹{total_amount:.2f}",
        )
        self.db.add(audit)
        await self.db.commit()
        await self.db.refresh(order)

        total_latency_ms = (time.monotonic() - start) * 1000

        return {
            "status": "PENDING_HITL" if order_status == OrderStatus.PENDING_APPROVAL else "PENDING_CONFIRMATION",
            "order_id": order.id,
            "transaction_id": order.transaction_id,
            "idempotency_key": idempotency_key,
            "customer_name": customer.name,
            "sku": sku,
            "item_name": item.name,
            "unit": item.unit,
            "quantity": quantity,
            "unit_price": item.price_per_unit,
            "total_amount": total_amount,
            "is_credit": is_credit,
            "credit_ok": credit_ok,
            "credit_shortfall": max(0, total_amount - credit_available) if is_credit else 0,
            "is_ambiguous": is_ambiguous,
            "hitl_reason": hitl_reason,
            "order_status": order_status.value,
            "trace": trace_steps,
            "total_latency_ms": round(total_latency_ms, 2),
        }

    async def confirm_order(self, order_id: str, session_id: str) -> Dict[str, Any]:
        """
        Confirm an order after voice read-back.
        Updates inventory and credit. Only for PENDING_CONFIRMATION status.
        """
        start = time.monotonic()

        result = await self.db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()

        if not order:
            return {"status": "ERROR", "error": "Order not found"}

        if order.status != OrderStatus.PENDING_CONFIRMATION:
            return {
                "status": "ERROR",
                "error": f"Order cannot be confirmed in status: {order.status.value}",
                "order_status": order.status.value,
            }

        cust_result = await self.db.execute(select(Customer).where(Customer.id == order.customer_id))
        customer = cust_result.scalar_one()

        inv_result = await self.db.execute(select(InventoryItem).where(InventoryItem.sku == order.sku))
        item = inv_result.scalar_one()

        old_status = order.status.value
        order.status = OrderStatus.CONFIRMED
        order.confirmed_at = datetime.now(timezone.utc)

        item.quantity_in_stock -= order.quantity

        if order.is_credit:
            customer.credit_used += order.total_amount

        ledger = LedgerEntry(
            customer_id=customer.id,
            order_id=order.id,
            entry_type=LedgerType.DEBIT,
            amount=order.total_amount,
            description=f"Order confirmed: {order.quantity}x{order.sku} ₹{order.total_amount:.2f}",
        )
        self.db.add(ledger)

        audit = AuditLog(
            event_type="ORDER_CONFIRMED",
            entity_type="order",
            entity_id=order.id,
            old_state=json.dumps({"status": old_status}),
            new_state=json.dumps({"status": "CONFIRMED", "confirmed_at": datetime.now(timezone.utc).isoformat()}),
            performed_by="voice_agent",
            session_id=session_id,
            details=f"Order confirmed by voice agent. Customer: {customer.name}, Amount: ₹{order.total_amount:.2f}",
        )
        self.db.add(audit)
        await self.db.commit()

        latency_ms = (time.monotonic() - start) * 1000
        return {
            "status": "CONFIRMED",
            "order_id": order.id,
            "transaction_id": order.transaction_id,
            "customer_name": customer.name,
            "sku": order.sku,
            "quantity": order.quantity,
            "total_amount": order.total_amount,
            "new_inventory": item.quantity_in_stock,
            "new_credit_used": customer.credit_used if order.is_credit else None,
            "latency_ms": round(latency_ms, 2),
        }

    async def reverse_order(self, order_id: str, session_id: str) -> Dict[str, Any]:
        """
        COMPENSATING REVERSAL - never deletes the original order.
        Creates a new REVERSAL ledger entry + restores inventory/credit.
        Original order row remains immutable with REVERSED status.
        """
        start = time.monotonic()

        result = await self.db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()

        if not order:
            return {"status": "ERROR", "error": "Order not found"}

        if order.status != OrderStatus.CONFIRMED:
            return {
                "status": "ERROR",
                "error": f"Only CONFIRMED orders can be reversed. Current status: {order.status.value}",
                "order_status": order.status.value,
            }

        cust_result = await self.db.execute(select(Customer).where(Customer.id == order.customer_id))
        customer = cust_result.scalar_one()

        inv_result = await self.db.execute(select(InventoryItem).where(InventoryItem.sku == order.sku))
        item = inv_result.scalar_one()

        old_status = order.status.value
        order.status = OrderStatus.REVERSED

        item.quantity_in_stock += order.quantity

        if order.is_credit:
            customer.credit_used = max(0.0, customer.credit_used - order.total_amount)

        reversal_ledger = LedgerEntry(
            customer_id=customer.id,
            order_id=order.id,
            entry_type=LedgerType.REVERSAL,
            amount=order.total_amount,
            description=f"REVERSAL of order {order.transaction_id}: {order.quantity}x{order.sku}",
        )
        self.db.add(reversal_ledger)

        audit = AuditLog(
            event_type="ORDER_REVERSED",
            entity_type="order",
            entity_id=order.id,
            old_state=json.dumps({"status": old_status, "quantity": order.quantity, "amount": order.total_amount}),
            new_state=json.dumps({
                "status": "REVERSED",
                "inventory_restored": order.quantity,
                "credit_restored": order.total_amount if order.is_credit else 0,
            }),
            performed_by="voice_agent",
            session_id=session_id,
            details=f"COMPENSATING REVERSAL. Original order NOT deleted. Inventory+credit restored for {customer.name}.",
        )
        self.db.add(audit)
        await self.db.commit()

        latency_ms = (time.monotonic() - start) * 1000
        return {
            "status": "REVERSED",
            "original_order_id": order.id,
            "transaction_id": order.transaction_id,
            "original_status_preserved": True,
            "customer_name": customer.name,
            "sku": order.sku,
            "quantity_restored": order.quantity,
            "amount_reversed": order.total_amount,
            "new_inventory": item.quantity_in_stock,
            "new_credit_used": customer.credit_used,
            "audit_log_created": True,
            "latency_ms": round(latency_ms, 2),
        }

    async def hitl_approve(
        self,
        order_id: str,
        action: str,
        new_quantity: Optional[int],
        notes: str,
        approved_by: str = "supervisor"
    ) -> Dict[str, Any]:
        """Human-in-the-loop approval/rejection/modification of pending orders."""
        start = time.monotonic()

        result = await self.db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()

        if not order:
            return {"status": "ERROR", "error": "Order not found"}

        if order.status != OrderStatus.PENDING_APPROVAL:
            return {"status": "ERROR", "error": f"Order is not pending approval. Status: {order.status.value}"}

        cust_result = await self.db.execute(select(Customer).where(Customer.id == order.customer_id))
        customer = cust_result.scalar_one()
        inv_result = await self.db.execute(select(InventoryItem).where(InventoryItem.sku == order.sku))
        item = inv_result.scalar_one()

        old_state = json.dumps({"status": order.status.value, "quantity": order.quantity, "total_amount": order.total_amount})

        if action == "reject":
            order.status = OrderStatus.REJECTED
            order.approval_notes = notes or "Rejected by supervisor"
            audit = AuditLog(
                event_type="HITL_REJECT",
                entity_type="order",
                entity_id=order.id,
                old_state=old_state,
                new_state=json.dumps({"status": OrderStatus.REJECTED.value}),
                performed_by=approved_by,
                session_id=order.session_id,
                details=f"HITL reject by {approved_by}. Notes: {order.approval_notes}",
            )
            self.db.add(audit)
            await self.db.commit()
            return {
                "status": "REJECTED",
                "order_id": order_id,
                "customer_name": customer.name,
                "sku": order.sku,
                "quantity": order.quantity,
                "total_amount": order.total_amount,
                "session_id": order.session_id,
                "action_taken": "reject",
                "notes": order.approval_notes,
                "custom_notes": notes.strip() if notes and notes.strip() else "",
            }

        elif action == "modify" and new_quantity and new_quantity > 0:
            order.quantity = new_quantity
            order.total_amount = item.price_per_unit * new_quantity
            # Keep status as PENDING_APPROVAL until supervisor explicitly clicks Approve
            order.approval_notes = notes.strip() if notes and notes.strip() else f"Quantity modified to {new_quantity} units"

        elif action == "approve":
            order.status = OrderStatus.PENDING_CONFIRMATION
            order.approval_notes = notes.strip() if notes and notes.strip() else "Approved by supervisor"
        else:
            return {"status": "ERROR", "error": "Invalid action or quantity"}

        audit = AuditLog(
            event_type=f"HITL_{action.upper()}",
            entity_type="order",
            entity_id=order.id,
            old_state=old_state,
            new_state=json.dumps({"status": order.status.value, "quantity": order.quantity, "total_amount": order.total_amount}),
            performed_by=approved_by,
            session_id=order.session_id,
            details=f"HITL {action} by {approved_by}. Notes: {order.approval_notes}",
        )
        self.db.add(audit)
        await self.db.commit()
        await self.db.refresh(order)

        latency_ms = (time.monotonic() - start) * 1000
        return {
            "status": order.status.value,
            "order_id": order.id,
            "transaction_id": order.transaction_id,
            "customer_name": customer.name,
            "sku": order.sku,
            "quantity": order.quantity,
            "total_amount": order.total_amount,
            "session_id": order.session_id,
            "action_taken": action,
            "notes": order.approval_notes,
            "custom_notes": notes.strip() if notes and notes.strip() else "",
            "latency_ms": round(latency_ms, 2),
        }
