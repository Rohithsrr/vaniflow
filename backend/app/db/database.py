from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    connect_args={"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {},
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """Create all tables and seed sample data."""
    from app.db import models  # noqa: F401 - registers models
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created")
    await seed_data()


async def seed_data():
    """Seed realistic Indian kirana sample data if DB is empty."""
    from app.db.models import Customer, InventoryItem
    async with AsyncSessionLocal() as session:
        from sqlalchemy import select, func
        result = await session.execute(select(func.count()).select_from(Customer))
        count = result.scalar()
        if count and count > 0:
            logger.info("DB already seeded, skipping.")
            return

        customers = [
            Customer(
                name="Raju Kirana",
                phone="9876543210",
                language_preference="hinglish",
                credit_limit=50000.0,
                credit_used=38000.0,
                address="12, Gandhi Nagar, Hyderabad",
            ),
            Customer(
                name="Sri Lakshmi Stores",
                phone="9123456780",
                language_preference="tenglish",
                credit_limit=75000.0,
                credit_used=20000.0,
                address="45, Kukatpally, Hyderabad",
            ),
            Customer(
                name="Balaji Mart",
                phone="9988776655",
                language_preference="tenglish",
                credit_limit=100000.0,
                credit_used=55000.0,
                address="88, SR Nagar, Hyderabad",
            ),
            Customer(
                name="Suresh General Store",
                phone="9112233445",
                language_preference="hinglish",
                credit_limit=30000.0,
                credit_used=5000.0,
                address="3, Dilsukhnagar, Hyderabad",
            ),
            Customer(
                name="Ramesh Provision",
                phone="9765432100",
                language_preference="hinglish",
                credit_limit=60000.0,
                credit_used=30000.0,
                address="77, LB Nagar, Hyderabad",
            ),
        ]
        for c in customers:
            session.add(c)

        inventory_items = [
            InventoryItem(
                sku="OIL-CRATE-15L",
                name="Cooking Oil Crate (15L x 1)",
                unit="crate",
                quantity_in_stock=120,
                price_per_unit=1800.0,
                reorder_level=20,
            ),
            InventoryItem(
                sku="RICE-BAG-25KG",
                name="Basmati Rice 25kg Bag",
                unit="bag",
                quantity_in_stock=80,
                price_per_unit=2200.0,
                reorder_level=15,
            ),
            InventoryItem(
                sku="DAL-TOOR-30KG",
                name="Toor Dal 30kg Sack",
                unit="sack",
                quantity_in_stock=50,
                price_per_unit=3600.0,
                reorder_level=10,
            ),
            InventoryItem(
                sku="SUGAR-50KG",
                name="Sugar 50kg Bag",
                unit="bag",
                quantity_in_stock=60,
                price_per_unit=2100.0,
                reorder_level=10,
            ),
            InventoryItem(
                sku="WHEAT-50KG",
                name="Wheat Flour 50kg Bag",
                unit="bag",
                quantity_in_stock=45,
                price_per_unit=1900.0,
                reorder_level=8,
            ),
            InventoryItem(
                sku="SALT-1KG",
                name="Iodized Salt 1kg Pack",
                unit="pack",
                quantity_in_stock=500,
                price_per_unit=25.0,
                reorder_level=100,
            ),
            InventoryItem(
                sku="TEA-500G",
                name="Tea Dust 500g Pack",
                unit="pack",
                quantity_in_stock=200,
                price_per_unit=120.0,
                reorder_level=40,
            ),
        ]
        for item in inventory_items:
            session.add(item)

        await session.commit()
        logger.info("Sample data seeded successfully.")
