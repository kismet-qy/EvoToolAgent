"""Mock 数据种子 — 支持按 initial_state_id 初始化不同数据库状态。"""
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete as sql_delete
from app.storage.models import User, Flight, Order, Refund, Trace, TraceStep


# ── 预定义状态 ──────────────────────────────────────────────────────────────

SEED_STATES: dict[str, dict] = {
    "success_active_refundable": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": True},
        ],
    },
    "flight_departed": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2024, 1, 15, 10, 0, 0),
             "status": "departed"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": True},
        ],
    },
    "non_refundable": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": False},
        ],
    },
    "already_cancelled": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
             "status": "cancelled", "paid_amount": 1200.0, "refundable": True},
        ],
    },
    "user_mismatch": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
            {"id": "user_002", "name": "Bob", "email": "bob@example.com"},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_002", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": True},
        ],
    },
    "missing_order": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled"},
        ],
        "orders": [],
    },
    "duplicate_cancel": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
             "status": "cancelled", "paid_amount": 1200.0, "refundable": True},
        ],
    },
}


async def reset_database(db: AsyncSession):
    """清空所有业务数据（保留表结构）。"""
    for model in [TraceStep, Trace, Refund, Order, Flight, User]:
        await db.execute(sql_delete(model))
    await db.commit()


async def seed_database(db: AsyncSession, initial_state_id: str = "success_active_refundable"):
    """根据 initial_state_id 写入对应 mock 数据。插入前先清空旧数据。"""
    await reset_database(db)

    state = SEED_STATES.get(initial_state_id)
    if not state:
        raise ValueError(f"未知的 initial_state_id: {initial_state_id}。"
                         f"可用值: {list(SEED_STATES.keys())}")

    for u in state.get("users", []):
        db.add(User(**u))
    for f in state.get("flights", []):
        db.add(Flight(**f))
    for o in state.get("orders", []):
        db.add(Order(**o))
    await db.commit()
