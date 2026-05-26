"""PostgreSQL compatibility check — verify connection, tables, row counts.

Usage:
  python scripts/check_postgres_compat.py              # connection + table init check
  python scripts/check_postgres_compat.py --seed-if-empty  # seed if orders table empty
  python scripts/check_postgres_compat.py --reset          # reset and re-seed

Requires DATABASE_URL to be postgresql+asyncpg://...
Exits 0 if PostgreSQL connection and table init succeed, 1 otherwise.
Never runs app server, never runs eval.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def _mask_url(url: str) -> str:
    if "@" in url:
        parts = url.split("@")
        prefix = parts[0].rsplit(":", 1)[0] + ":***"
        return f"{prefix}@{'@'.join(parts[1:])}"
    return url


def _is_postgresql(db_url: str) -> bool:
    return "postgresql" in db_url or "asyncpg" in db_url


async def _table_count(db, model) -> int:
    from sqlalchemy import select, func
    result = await db.execute(select(func.count()).select_from(model))
    return result.scalar() or 0


async def run(seed_if_empty: bool = False, reset: bool = False):
    from app.core.config import settings
    from app.storage.database import init_db, close_db, async_session

    db_url = settings.DATABASE_URL

    # ── Verify PostgreSQL backend ──
    if not _is_postgresql(db_url):
        print("ERROR: Current DATABASE_URL is not PostgreSQL.")
        print(f"  Current: {_mask_url(db_url)}")
        print("  Set DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/evotoolagent")
        print("  Example (PowerShell): $env:DATABASE_URL=\"postgresql+asyncpg://postgres:postgres@localhost:5432/evotoolagent\"")
        sys.exit(1)

    print(f"Database URL: {_mask_url(db_url)}")
    print("Backend: PostgreSQL\n")

    # ── Test connection ──
    from sqlalchemy import text
    try:
        async with async_session() as db:
            await db.execute(text("SELECT 1"))
        print("DB connection: OK (SELECT 1 succeeded)")
    except Exception as e:
        print(f"DB connection: FAILED — {e}")
        sys.exit(1)

    # ── Init tables ──
    try:
        await init_db()
        print("Tables ensured (create_all).")
    except Exception as e:
        print(f"Table init: FAILED — {e}")
        sys.exit(1)

    # ── Seed if requested ──
    if reset:
        print("\n--reset passed: clearing and re-seeding...")
        from app.storage.seed import reset_database, seed_database
        async with async_session() as db:
            await reset_database(db)
            await seed_database(db)
        print("Seed complete (reset).")
    elif seed_if_empty:
        from app.storage.models import Order
        async with async_session() as db:
            order_count = await _table_count(db, Order)
        if order_count == 0:
            print("\nOrders table is empty, seeding...")
            from app.storage.seed import seed_database
            async with async_session() as db:
                await seed_database(db)
            print("Seed complete (seed-if-empty).")
        else:
            print(f"\nOrders table has {order_count} rows, skipping seed.")

    # ── Print table info ──
    print()
    try:
        from app.storage.models import User, Order, Flight, Trace, TraceStep
        async with async_session() as db:
            users = await _table_count(db, User)
            flights = await _table_count(db, Flight)
            orders = await _table_count(db, Order)
            traces = await _table_count(db, Trace)
            trace_steps = await _table_count(db, TraceStep)
            print(f"Row counts:")
            print(f"  users:       {users}")
            print(f"  flights:     {flights}")
            print(f"  orders:      {orders}")
            print(f"  traces:      {traces}")
            print(f"  trace_steps: {trace_steps}")
    except Exception as e:
        print(f"Row count query failed: {e}")

    await close_db()
    print("\nPostgreSQL compatibility check: PASSED")
    sys.exit(0)


if __name__ == "__main__":
    seed_if_empty = "--seed-if-empty" in sys.argv
    reset = "--reset" in sys.argv
    asyncio.run(run(seed_if_empty=seed_if_empty, reset=reset))
