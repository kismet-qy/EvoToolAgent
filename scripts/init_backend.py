"""Backend init script — create tables and optionally seed data.

Usage:
  python scripts/init_backend.py                    # create tables only
  python scripts/init_backend.py --seed-if-empty    # seed if DB is empty
  python scripts/init_backend.py --reset            # reset and re-seed

Never silently resets data without --reset.
Reuses seed logic from app/storage/seed.py.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import select, func
from app.storage.database import init_db, close_db, async_session, Base
from app.storage.seed import seed_database, reset_database, SEED_STATES


def _mask_url(url: str) -> str:
    """Mask password in database URL for display."""
    if "@" in url:
        parts = url.split("@")
        prefix = parts[0].rsplit(":", 1)[0] + ":***"
        return f"{prefix}@{'@'.join(parts[1:])}"
    return url


async def _table_count(db, model) -> int:
    result = await db.execute(select(func.count()).select_from(model))
    return result.scalar() or 0


def _db_backend_label(db_url: str) -> str:
    if db_url.startswith("sqlite"):
        return "sqlite"
    if "postgresql" in db_url or "asyncpg" in db_url:
        return "postgresql"
    return "unknown"


async def run(reset: bool = False, seed_if_empty: bool = False):
    from app.core.config import settings

    print(f"Database backend: {_db_backend_label(settings.DATABASE_URL)}")
    print(f"Database URL: {_mask_url(settings.DATABASE_URL)}")

    # Create tables
    await init_db()
    print("Tables ensured (create_all).")

    # Check if seed is needed
    if reset:
        print("--reset passed: clearing and re-seeding...")
        async with async_session() as db:
            await reset_database(db)
            await seed_database(db)
        print("Seed complete (reset).")
    elif seed_if_empty:
        async with async_session() as db:
            from app.storage.models import Order
            order_count = await _table_count(db, Order)
        if order_count == 0:
            print("Database is empty, seeding...")
            async with async_session() as db:
                await seed_database(db)
            print("Seed complete (seed-if-empty).")
        else:
            print(f"Database has {order_count} orders, skipping seed.")

    # Print row counts
    try:
        async with async_session() as db:
            from app.storage.models import User, Order, Flight, Trace
            users = await _table_count(db, User)
            orders = await _table_count(db, Order)
            flights = await _table_count(db, Flight)
            traces = await _table_count(db, Trace)
            print(f"Row counts: users={users}, flights={flights}, orders={orders}, traces={traces}")
    except Exception as e:
        print(f"Row count query failed: {e}")

    await close_db()
    print("Done.")


if __name__ == "__main__":
    reset = "--reset" in sys.argv
    seed_if_empty = "--seed-if-empty" in sys.argv
    asyncio.run(run(reset=reset, seed_if_empty=seed_if_empty))
