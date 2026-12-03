"""
VaniFlow REST API Routes
"""
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from app.db.database import get_db, seed_data
from app.db.models import Customer, InventoryItem, Order, LedgerEntry, AuditLog, TelemetrySession, OrderStatus
from app.schemas.orders import (
    CustomerCreate, CustomerOut, InventoryOut, OrderOut, AuditLogOut, HITLApprovalRequest
)
from app.services.order_service import OrderService
from app.api.websocket import notify_session_hitl

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health")
async def health():
    return {"status": "ok", "service": "VaniFlow API"}


@router.get("/customers", response_model=list[CustomerOut])
async def list_customers(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Customer).where(Customer.is_active == True))
    customers = result.scalars().all()
    return [CustomerOut.from_orm_customer(c) for c in customers]


@router.post("/customers")
async def create_customer(payload: CustomerCreate, db: AsyncSession = Depends(get_db)):
    svc = OrderService(db)
    result = await svc.create_customer(
        name=payload.name,
        phone=payload.phone,
        language_preference=payload.language_preference,
        credit_limit=payload.credit_limit,
        address=payload.address,
    )
    if result.get("status") == "ERROR":
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.post("/demo/reset")
async def reset_demo_data(db: AsyncSession = Depends(get_db)):
    """Reset orders, ledger, audit logs, and re-seed default customers & inventory for clean demo runs."""
    from sqlalchemy import delete
    await db.execute(delete(LedgerEntry))
    await db.execute(delete(Order))
    await db.execute(delete(AuditLog))
    await db.execute(delete(TelemetrySession))
    await db.execute(delete(InventoryItem))
    await db.execute(delete(Customer))
    await db.commit()
    await seed_data()
    return {"status": "ok", "message": "Demo data reset to initial seeded state"}


@router.get("/inventory", response_model=list[InventoryOut])
async def list_inventory(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(InventoryItem).where(InventoryItem.is_active == True))
    return result.scalars().all()


@router.get("/orders", response_model=list[OrderOut])
async def list_orders(
    status: Optional[str] = None,
    limit: int = Query(50, le=200),
    db: AsyncSession = Depends(get_db)
):
    q = select(Order).order_by(desc(Order.created_at)).limit(limit)
    if status:
        try:
            status_enum = OrderStatus(status)
            q = q.where(Order.status == status_enum)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    result = await db.execute(q)
    orders = result.scalars().all()
    out = []
    for o in orders:
        cust_res = await db.execute(select(Customer).where(Customer.id == o.customer_id))
        cust = cust_res.scalar_one_or_none()
        d = OrderOut.model_validate(o)
        d.customer_name = cust.name if cust else None
        out.append(d)
    return out


@router.get("/orders/pending-approval", response_model=list[OrderOut])
async def pending_approval_orders(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Order)
        .where(Order.status == OrderStatus.PENDING_APPROVAL)
        .order_by(desc(Order.created_at))
    )
    orders = result.scalars().all()
    out = []
    for o in orders:
        cust_res = await db.execute(select(Customer).where(Customer.id == o.customer_id))
        cust = cust_res.scalar_one_or_none()
        d = OrderOut.model_validate(o)
        d.customer_name = cust.name if cust else None
        out.append(d)
    return out


@router.post("/orders/{order_id}/hitl")
async def hitl_action(
    order_id: str,
    request: HITLApprovalRequest,
    db: AsyncSession = Depends(get_db)
):
    svc = OrderService(db)
    result = await svc.hitl_approve(
        order_id=order_id,
        action=request.action,
        new_quantity=request.new_quantity,
        notes=request.notes or "",
        approved_by="supervisor",
    )
    if result.get("status") == "ERROR":
        raise HTTPException(status_code=400, detail=result["error"])

    # Resume voice agent workflow only on approve/reject (modify keeps it in PENDING_APPROVAL)
    if result.get("session_id") and request.action in ("approve", "reject"):
        await notify_session_hitl(result["session_id"], result)

    return result


@router.get("/audit-logs", response_model=list[AuditLogOut])
async def list_audit_logs(
    limit: int = Query(100, le=500),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit)
    )
    return result.scalars().all()


@router.get("/dashboard")
async def dashboard(db: AsyncSession = Depends(get_db)):
    customers_res = await db.execute(select(Customer).where(Customer.is_active == True))
    customers = customers_res.scalars().all()

    inv_res = await db.execute(select(InventoryItem).where(InventoryItem.is_active == True))
    inventory = inv_res.scalars().all()

    orders_res = await db.execute(select(Order).order_by(desc(Order.created_at)).limit(50))
    orders = orders_res.scalars().all()

    pending_res = await db.execute(
        select(Order).where(Order.status == OrderStatus.PENDING_APPROVAL).order_by(desc(Order.created_at))
    )
    pending = pending_res.scalars().all()

    audit_res = await db.execute(
        select(AuditLog).order_by(desc(AuditLog.created_at)).limit(50)
    )
    audits = audit_res.scalars().all()

    async def enrich_orders(order_list):
        out = []
        for o in order_list:
            cust_res = await db.execute(select(Customer).where(Customer.id == o.customer_id))
            cust = cust_res.scalar_one_or_none()
            d = OrderOut.model_validate(o)
            d.customer_name = cust.name if cust else None
            out.append(d)
        return out

    orders_enriched = await enrich_orders(orders)
    pending_enriched = await enrich_orders(pending)

    return {
        "customers": [CustomerOut.from_orm_customer(c) for c in customers],
        "inventory": [InventoryOut.model_validate(i) for i in inventory],
        "orders": orders_enriched,
        "pending_approvals": pending_enriched,
        "audit_logs": [AuditLogOut.model_validate(a) for a in audits],
    }


@router.post("/orders/lookup-customer")
async def api_lookup_customer(payload: dict, db: AsyncSession = Depends(get_db)):
    svc = OrderService(db)
    return await svc.lookup_customer(payload.get("name", ""))


@router.post("/orders/check-inventory")
async def api_check_inventory(payload: dict, db: AsyncSession = Depends(get_db)):
    svc = OrderService(db)
    return await svc.check_inventory(payload.get("sku", ""), payload.get("quantity", 1))


@router.post("/inventory/{sku}/restock")
async def restock_inventory(sku: str, payload: dict = None, db: AsyncSession = Depends(get_db)):
    qty = int((payload or {}).get("quantity", 50))
    if qty <= 0:
        raise HTTPException(status_code=400, detail="Restock quantity must be positive")
    res = await db.execute(select(InventoryItem).where(InventoryItem.sku == sku))
    item = res.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail=f"SKU {sku} not found")
    old_qty = item.quantity_in_stock
    item.quantity_in_stock += qty
    db.add(AuditLog(
        event_type="INVENTORY_RESTOCKED",
        entity_type="inventory",
        entity_id=item.sku,
        old_state=f'{{"quantity_in_stock": {old_qty}}}',
        new_state=f'{{"quantity_in_stock": {item.quantity_in_stock}}}',
        performed_by="supervisor",
        details=f"Restocked {item.sku} by +{qty} ({old_qty} -> {item.quantity_in_stock})",
    ))
    await db.commit()
    return {"status": "ok", "sku": item.sku, "new_stock": item.quantity_in_stock}
