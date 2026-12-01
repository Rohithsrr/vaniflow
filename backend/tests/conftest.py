import asyncio
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.db.database import Base
from app.db.models import Customer, InventoryItem, Order, LedgerEntry, AuditLog, TelemetrySession
import uuid


TEST_DB_URL = "sqlite+aiosqlite:///./test_vaniflow.db"


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_engine():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine):
    session_factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture(scope="function")
async def sample_customer(db_session):
    customer = Customer(
        id=str(uuid.uuid4()),
        name="Test Raju Kirana",
        phone="9876543210",
        language_preference="hinglish",
        credit_limit=50000.0,
        credit_used=20000.0,
        address="Test Address, Hyderabad",
    )
    db_session.add(customer)
    await db_session.commit()
    await db_session.refresh(customer)
    return customer


@pytest_asyncio.fixture(scope="function")
async def sample_customer_near_limit(db_session):
    """Customer who is very close to their credit limit."""
    customer = Customer(
        id=str(uuid.uuid4()),
        name="Overlimit Sharma",
        phone="9000000001",
        language_preference="hinglish",
        credit_limit=50000.0,
        credit_used=47000.0,  # Only Rs 3000 remaining
        address="Near Limit Street",
    )
    db_session.add(customer)
    await db_session.commit()
    await db_session.refresh(customer)
    return customer


@pytest_asyncio.fixture(scope="function")
async def sample_inventory(db_session):
    item = InventoryItem(
        id=str(uuid.uuid4()),
        sku="OIL-CRATE-15L",
        name="Cooking Oil Crate (15L x 1)",
        unit="crate",
        quantity_in_stock=100,
        price_per_unit=1800.0,
        reorder_level=20,
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)
    return item


@pytest_asyncio.fixture(scope="function")
async def confirmed_order(db_session, sample_customer, sample_inventory):
    """A pre-confirmed order for reversal testing."""
    from app.services.order_service import OrderService
    svc = OrderService(db_session)
    # First create pending
    result = await svc.create_pending_order(
        customer_id=sample_customer.id,
        sku="OIL-CRATE-15L",
        quantity=5,
        is_credit=False,
        session_id="test-session-confirm",
        idempotency_key="test-confirm-idem-001",
    )
    # Then confirm
    confirmed = await svc.confirm_order(result["order_id"], "test-session-confirm")
    return confirmed
