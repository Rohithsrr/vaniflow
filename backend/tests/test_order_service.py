"""
VaniFlow Backend Tests - Comprehensive test suite for OrderService.
Tests: idempotency, stock checks, credit limit policy, HITL approval, compensating reversal.
"""
import pytest
import uuid
from sqlalchemy import select
from app.services.order_service import OrderService
from app.db.models import Order, OrderStatus, AuditLog, LedgerEntry, InventoryItem, Customer


@pytest.mark.asyncio
class TestCustomerLookup:
    async def test_lookup_existing_customer(self, db_session, sample_customer):
        svc = OrderService(db_session)
        result = await svc.lookup_customer("Raju")
        assert result["found"] is True
        assert len(result["results"]) >= 1
        assert "Test Raju Kirana" in [r["name"] for r in result["results"]]

    async def test_lookup_nonexistent_customer(self, db_session):
        svc = OrderService(db_session)
        result = await svc.lookup_customer("NonExistentXYZ123")
        assert result["found"] is False
        assert result["results"] == []

    async def test_lookup_partial_name(self, db_session, sample_customer):
        svc = OrderService(db_session)
        result = await svc.lookup_customer("Kirana")
        assert result["found"] is True


@pytest.mark.asyncio
class TestInventoryCheck:
    async def test_check_sufficient_stock(self, db_session, sample_inventory):
        svc = OrderService(db_session)
        result = await svc.check_inventory("OIL-CRATE-15L", 10)
        assert result["available"] is True
        assert result["in_stock"] == 100
        assert result["price_per_unit"] == 1800.0
        assert result["total_amount"] == 18000.0

    async def test_check_insufficient_stock(self, db_session, sample_inventory):
        svc = OrderService(db_session)
        result = await svc.check_inventory("OIL-CRATE-15L", 500)
        assert result["available"] is False

    async def test_check_nonexistent_sku(self, db_session):
        svc = OrderService(db_session)
        result = await svc.check_inventory("FAKE-SKU-999", 1)
        assert result["available"] is False
        assert "not found" in result.get("error", "").lower()


@pytest.mark.asyncio
class TestCreatePendingOrder:
    async def test_normal_cash_order_passes_all_checks(self, db_session, sample_customer, sample_inventory):
        svc = OrderService(db_session)
        result = await svc.create_pending_order(
            customer_id=sample_customer.id,
            sku="OIL-CRATE-15L",
            quantity=5,
            is_credit=False,
            session_id="test-session-001",
            idempotency_key="test-idem-001",
        )
        assert result["status"] == "PENDING_CONFIRMATION"
        assert result["quantity"] == 5
        assert result["total_amount"] == 9000.0
        assert "IDEMPOTENCY_CHECK" in [t["step"] for t in result["trace"]]
        assert "STOCK_CHECK" in [t["step"] for t in result["trace"]]
        assert "CREDIT_LIMIT_CHECK" in [t["step"] for t in result["trace"]]

    async def test_trace_steps_all_pass_for_valid_order(self, db_session, sample_customer, sample_inventory):
        svc = OrderService(db_session)
        result = await svc.create_pending_order(
            customer_id=sample_customer.id,
            sku="OIL-CRATE-15L",
            quantity=3,
            is_credit=False,
            session_id="test-session-trace",
            idempotency_key="test-idem-trace-001",
        )
        trace = {t["step"]: t["result"] for t in result["trace"]}
        assert trace.get("IDEMPOTENCY_CHECK") == "PASS"
        assert trace.get("STOCK_CHECK") == "PASS"
        assert trace.get("CREDIT_LIMIT_CHECK") == "PASS"

    async def test_credit_order_within_limit_passes(self, db_session, sample_customer, sample_inventory):
        """Credit order that fits within available credit."""
        # sample_customer: limit=50000, used=20000, available=30000
        svc = OrderService(db_session)
        result = await svc.create_pending_order(
            customer_id=sample_customer.id,
            sku="OIL-CRATE-15L",
            quantity=5,  # 5 * 1800 = 9000, within 30000 available
            is_credit=True,
            session_id="test-session-credit",
            idempotency_key="test-idem-credit-001",
        )
        assert result["status"] == "PENDING_CONFIRMATION"
        assert result["credit_ok"] is True

    async def test_credit_order_exceeds_limit_pauses_for_hitl(self, db_session, sample_customer_near_limit, sample_inventory):
        """
        CRITICAL: Credit order exceeding limit must pause for HITL, NOT proceed.
        Customer: credit_limit=50000, credit_used=47000, available=3000
        Order: 10 crates * 1800 = 18000 > 3000 available
        """
        svc = OrderService(db_session)
        result = await svc.create_pending_order(
            customer_id=sample_customer_near_limit.id,
            sku="OIL-CRATE-15L",
            quantity=10,  # 10 * 1800 = 18000, exceeds 3000 available
            is_credit=True,
            session_id="test-session-hitl",
            idempotency_key="test-idem-hitl-001",
        )
        assert result["status"] == "PENDING_HITL"
        assert result["order_status"] == "PENDING_APPROVAL"
        assert result["credit_ok"] is False
        assert result["credit_shortfall"] > 0

        # Verify order is in DB with PENDING_APPROVAL status
        from sqlalchemy import select
        order_res = await db_session.execute(
            select(Order).where(Order.idempotency_key == "test-idem-hitl-001")
        )
        order = order_res.scalar_one()
        assert order.status == OrderStatus.PENDING_APPROVAL

    async def test_insufficient_stock_returns_error(self, db_session, sample_customer, sample_inventory):
        svc = OrderService(db_session)
        result = await svc.create_pending_order(
            customer_id=sample_customer.id,
            sku="OIL-CRATE-15L",
            quantity=9999,
            is_credit=False,
            session_id="test-session-stock",
            idempotency_key="test-idem-stock-001",
        )
        assert result["status"] == "ERROR"
        assert "stock" in result["error"].lower() or "insufficient" in result["error"].lower()

    async def test_ambiguous_audio_pauses_for_hitl(self, db_session, sample_customer, sample_inventory):
        """Noisy/ambiguous quantity must pause in PENDING_APPROVAL even if credit is OK."""
        svc = OrderService(db_session)
        result = await svc.create_pending_order(
            customer_id=sample_customer.id,
            sku="OIL-CRATE-15L",
            quantity=5,
            is_credit=False,
            session_id="test-session-ambig",
            idempotency_key="test-idem-ambig-001",
            is_ambiguous=True,
            ambiguity_reason="Heard '15 or 50' under heavy street noise",
        )
        assert result["status"] == "PENDING_HITL"
        assert result["order_status"] == "PENDING_APPROVAL"
        assert result["hitl_reason"] == "AMBIGUOUS_AUDIO"
        trace = {t["step"]: t["result"] for t in result["trace"]}
        assert trace.get("AUDIO_CONFIDENCE_CHECK") == "PAUSED_FOR_HITL"

    async def test_quantity_correction_supersedes_previous_pending_hitl(self, db_session, sample_customer_near_limit, sample_inventory):
        """Updating quantity in the same session supersedes the previous pending HITL order."""
        svc = OrderService(db_session)
        first = await svc.create_pending_order(
            customer_id=sample_customer_near_limit.id,
            sku="OIL-CRATE-15L",
            quantity=10,
            is_credit=True,
            session_id="test-session-supersede",
            idempotency_key="test-idem-sup-10",
        )
        second = await svc.create_pending_order(
            customer_id=sample_customer_near_limit.id,
            sku="OIL-CRATE-15L",
            quantity=15,
            is_credit=True,
            session_id="test-session-supersede",
            idempotency_key="test-idem-sup-15",
        )
        assert second["status"] == "PENDING_HITL"

        pending_res = await db_session.execute(
            select(Order).where(
                Order.session_id == "test-session-supersede",
                Order.status == OrderStatus.PENDING_APPROVAL,
            )
        )
        pending_orders = pending_res.scalars().all()
        assert len(pending_orders) == 1
        assert pending_orders[0].id == second["order_id"]
        assert pending_orders[0].quantity == 15

        old_res = await db_session.execute(select(Order).where(Order.id == first["order_id"]))
        old_order = old_res.scalar_one()
        assert old_order.status == OrderStatus.REJECTED


@pytest.mark.asyncio
class TestIdempotency:
    async def test_duplicate_order_returns_existing(self, db_session, sample_customer, sample_inventory):
        """
        CRITICAL: Same idempotency key must return the existing order,
        not create a duplicate. Prevents noisy audio retry duplicates.
        """
        svc = OrderService(db_session)
        idem_key = f"test-idem-dup-{uuid.uuid4()}"

        result1 = await svc.create_pending_order(
            customer_id=sample_customer.id,
            sku="OIL-CRATE-15L",
            quantity=5,
            is_credit=False,
            session_id="test-session-dup",
            idempotency_key=idem_key,
        )
        result2 = await svc.create_pending_order(
            customer_id=sample_customer.id,
            sku="OIL-CRATE-15L",
            quantity=5,
            is_credit=False,
            session_id="test-session-dup",
            idempotency_key=idem_key,
        )

        assert result2["status"] == "DUPLICATE"
        assert result2["order_id"] == result1["order_id"]

        # Verify only ONE order in DB
        from sqlalchemy import func
        count_res = await db_session.execute(
            select(func.count()).select_from(Order).where(Order.idempotency_key == idem_key)
        )
        count = count_res.scalar()
        assert count == 1

    async def test_different_idempotency_keys_create_separate_orders(self, db_session, sample_customer, sample_inventory):
        svc = OrderService(db_session)
        result1 = await svc.create_pending_order(
            customer_id=sample_customer.id,
            sku="OIL-CRATE-15L",
            quantity=2,
            is_credit=False,
            session_id="test-session-sep",
            idempotency_key=f"unique-key-{uuid.uuid4()}",
        )
        result2 = await svc.create_pending_order(
            customer_id=sample_customer.id,
            sku="OIL-CRATE-15L",
            quantity=3,
            is_credit=False,
            session_id="test-session-sep",
            idempotency_key=f"unique-key-{uuid.uuid4()}",
        )
        assert result1["order_id"] != result2["order_id"]


@pytest.mark.asyncio
class TestConfirmOrder:
    async def test_confirm_pending_order_updates_inventory_and_credit(self, db_session, sample_customer, sample_inventory):
        svc = OrderService(db_session)
        # Create pending
        create_result = await svc.create_pending_order(
            customer_id=sample_customer.id,
            sku="OIL-CRATE-15L",
            quantity=5,
            is_credit=True,
            session_id="test-confirm-session",
            idempotency_key="test-confirm-idem-001",
        )
        order_id = create_result["order_id"]
        initial_stock = 100
        initial_credit_used = sample_customer.credit_used

        # Confirm
        result = await svc.confirm_order(order_id, "test-confirm-session")
        assert result["status"] == "CONFIRMED"
        assert result["new_inventory"] == initial_stock - 5

        # Check inventory was updated
        inv_res = await db_session.execute(
            select(InventoryItem).where(InventoryItem.sku == "OIL-CRATE-15L")
        )
        item = inv_res.scalar_one()
        assert item.quantity_in_stock == initial_stock - 5

        # Check credit was updated for credit purchase
        cust_res = await db_session.execute(
            select(Customer).where(Customer.id == sample_customer.id)
        )
        customer = cust_res.scalar_one()
        assert customer.credit_used == initial_credit_used + (5 * 1800.0)

    async def test_confirm_non_pending_order_fails(self, db_session, confirmed_order):
        svc = OrderService(db_session)
        order_id = confirmed_order["order_id"]
        # Already confirmed, cannot confirm again
        result = await svc.confirm_order(order_id, "test-session-double-confirm")
        assert result["status"] == "ERROR"

    async def test_confirm_nonexistent_order_fails(self, db_session):
        svc = OrderService(db_session)
        result = await svc.confirm_order("nonexistent-id-xyz", "test-session")
        assert result["status"] == "ERROR"


@pytest.mark.asyncio
class TestHITLApproval:
    async def test_approve_pending_approval_order(self, db_session, sample_customer_near_limit, sample_inventory):
        """HITL approval changes status to PENDING_CONFIRMATION."""
        svc = OrderService(db_session)
        # Create order that triggers HITL
        create_result = await svc.create_pending_order(
            customer_id=sample_customer_near_limit.id,
            sku="OIL-CRATE-15L",
            quantity=10,
            is_credit=True,
            session_id="test-hitl-approve-session",
            idempotency_key="test-hitl-approve-idem-001",
        )
        assert create_result["status"] == "PENDING_HITL"
        order_id = create_result["order_id"]

        # Approve
        result = await svc.hitl_approve(order_id, "approve", None, "Override approved by manager", "supervisor")
        assert result["status"] == "PENDING_CONFIRMATION"
        assert result["action_taken"] == "approve"

        # Verify DB state
        order_res = await db_session.execute(select(Order).where(Order.id == order_id))
        order = order_res.scalar_one()
        assert order.status == OrderStatus.PENDING_CONFIRMATION

    async def test_reject_pending_approval_order(self, db_session, sample_customer_near_limit, sample_inventory):
        """HITL rejection sets status to REJECTED."""
        svc = OrderService(db_session)
        create_result = await svc.create_pending_order(
            customer_id=sample_customer_near_limit.id,
            sku="OIL-CRATE-15L",
            quantity=10,
            is_credit=True,
            session_id="test-hitl-reject-session",
            idempotency_key="test-hitl-reject-idem-001",
        )
        order_id = create_result["order_id"]

        result = await svc.hitl_approve(order_id, "reject", None, "Credit not approved", "supervisor")
        assert result["status"] == "REJECTED"

    async def test_modify_quantity_on_hitl(self, db_session, sample_customer_near_limit, sample_inventory):
        """HITL modify updates qty/total while staying in PENDING_APPROVAL until approved."""
        svc = OrderService(db_session)
        create_result = await svc.create_pending_order(
            customer_id=sample_customer_near_limit.id,
            sku="OIL-CRATE-15L",
            quantity=10,
            is_credit=True,
            session_id="test-hitl-modify-session",
            idempotency_key="test-hitl-modify-idem-001",
        )
        order_id = create_result["order_id"]

        mod_result = await svc.hitl_approve(order_id, "modify", 2, "Reduced to 2 crates", "supervisor")
        assert mod_result["quantity"] == 2
        assert mod_result["total_amount"] == 2 * 1800.0
        assert mod_result["status"] == "PENDING_APPROVAL"
        assert mod_result["custom_notes"] == "Reduced to 2 crates"

        app_result = await svc.hitl_approve(order_id, "approve", None, "Pay within 7 days", "supervisor")
        assert app_result["status"] == "PENDING_CONFIRMATION"
        assert app_result["custom_notes"] == "Pay within 7 days"

    async def test_hitl_on_non_pending_order_fails(self, db_session, confirmed_order):
        svc = OrderService(db_session)
        result = await svc.hitl_approve(
            confirmed_order["order_id"], "approve", None, "Should fail", "supervisor"
        )
        assert result["status"] == "ERROR"


@pytest.mark.asyncio
class TestCompensatingReversal:
    async def test_reverse_confirmed_order_preserves_original_row(self, db_session, confirmed_order, sample_inventory):
        """
        CRITICAL: Reversal must NEVER delete the original order row.
        Original row must remain with REVERSED status.
        A new REVERSAL ledger entry must be created.
        An audit log must record the reversal.
        """
        svc = OrderService(db_session)
        order_id = confirmed_order["order_id"]

        # Get pre-reversal state
        order_res = await db_session.execute(select(Order).where(Order.id == order_id))
        original_order = order_res.scalar_one()
        original_quantity = original_order.quantity
        original_amount = original_order.total_amount

        inv_res = await db_session.execute(select(InventoryItem).where(InventoryItem.sku == "OIL-CRATE-15L"))
        item_before = inv_res.scalar_one()
        stock_before = item_before.quantity_in_stock

        # Reverse
        result = await svc.reverse_order(order_id, "test-reversal-session")
        assert result["status"] == "REVERSED"
        assert result["original_order_id"] == order_id
        assert result["original_status_preserved"] is True
        assert result["quantity_restored"] == original_quantity

        # CRITICAL: Original order row MUST still exist with REVERSED status
        await db_session.refresh(original_order)
        assert original_order.status == OrderStatus.REVERSED, \
            "Original order row must be preserved with REVERSED status (never deleted)"

        # Inventory must be restored
        await db_session.refresh(item_before)
        assert item_before.quantity_in_stock == stock_before + original_quantity

        # Reversal ledger entry must exist
        ledger_res = await db_session.execute(
            select(LedgerEntry).where(LedgerEntry.order_id == order_id)
        )
        ledger_entries = ledger_res.scalars().all()
        from app.db.models import LedgerType
        reversal_entries = [e for e in ledger_entries if e.entry_type == LedgerType.REVERSAL]
        assert len(reversal_entries) >= 1, "A REVERSAL ledger entry must exist"

        # Audit log must record the reversal
        audit_res = await db_session.execute(
            select(AuditLog).where(
                AuditLog.entity_id == order_id,
                AuditLog.event_type == "ORDER_REVERSED"
            )
        )
        audit_entries = audit_res.scalars().all()
        assert len(audit_entries) >= 1, "Audit log must record ORDER_REVERSED"

    async def test_reverse_unconfirmed_order_fails(self, db_session, sample_customer, sample_inventory):
        """Cannot reverse a PENDING_CONFIRMATION order."""
        svc = OrderService(db_session)
        create_result = await svc.create_pending_order(
            customer_id=sample_customer.id,
            sku="OIL-CRATE-15L",
            quantity=2,
            is_credit=False,
            session_id="test-reverse-pending",
            idempotency_key="test-rev-pending-idem-001",
        )
        result = await svc.reverse_order(create_result["order_id"], "test-reverse-pending")
        assert result["status"] == "ERROR"
        assert "CONFIRMED" in result["error"]

    async def test_reverse_nonexistent_order_fails(self, db_session):
        svc = OrderService(db_session)
        result = await svc.reverse_order("nonexistent-order-id-xyz", "test-session")
        assert result["status"] == "ERROR"
        assert "not found" in result["error"].lower()

    async def test_audit_log_created_on_reversal(self, db_session, confirmed_order):
        """Every reversal must create an immutable audit log entry."""
        svc = OrderService(db_session)
        order_id = confirmed_order["order_id"]
        await svc.reverse_order(order_id, "test-audit-session")

        audit_res = await db_session.execute(
            select(AuditLog).where(AuditLog.event_type == "ORDER_REVERSED")
        )
        entries = audit_res.scalars().all()
        assert len(entries) >= 1

        # Audit entry must contain reversal details
        audit = entries[0]
        assert "REVERSED" in (audit.new_state or "")
