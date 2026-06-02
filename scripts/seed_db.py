"""V2.3 完整种子数据 — 8 个订单覆盖全场景。

用法:
  python scripts/seed_db.py          # 仅 seed（不清空）
  python scripts/seed_db.py --reset  # 清空后重新 seed
"""

import asyncio
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.storage.database import init_db, async_session, close_db
from app.storage.seed import reset_database, _seed_base_data, _seed_flight_seats
from app.storage.models import User, Flight, Order, Passenger


SEED_USERS = [
    {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
    {"id": "user_002", "name": "Bob", "email": "bob@example.com"},
]

SEED_PASSENGERS = [
    {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
    {"id": "passenger_002", "name": "Bob", "age": 12, "is_exit_row_eligible": False},
]

SEED_FLIGHTS = [
    {
        "id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
        "destination": "Beijing",
        "departure_time": datetime(2099, 12, 31, 10, 0, 0),
        "arrival_time": datetime(2099, 12, 31, 12, 30, 0),
        "status": "scheduled", "delay_minutes": 0,
        "terminal": "T2", "gate": "B12", "aircraft_type": "A320",
        "aircraft_id": "aircraft_a320",
    },
]

SEED_ORDERS = [
    # order_001: 主力测试订单 — flex, economy, 全额退款, 可换座, 可升舱
    {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
     "status": "active", "paid_amount": 1200.0, "refundable": True,
     "current_seat": "12A", "cabin_class": "economy", "ticket_type": "flex",
     "passenger_id": "passenger_001"},

    # order_002: standard 票 — 部分退款
    {"id": "order_002", "user_id": "user_001", "flight_id": "flight_001",
     "status": "active", "paid_amount": 800.0, "refundable": True,
     "current_seat": "14D", "cabin_class": "economy", "ticket_type": "standard",
     "passenger_id": "passenger_001"},

    # order_003: close to departure — 高退票费
    {"id": "order_003", "user_id": "user_001", "flight_id": "flight_001",
     "status": "active", "paid_amount": 1500.0, "refundable": True,
     "current_seat": "14F", "cabin_class": "economy", "ticket_type": "flex",
     "passenger_id": "passenger_001"},

    # order_004: checked_in — 不能自助换座
    {"id": "order_004", "user_id": "user_001", "flight_id": "flight_001",
     "status": "checked_in", "paid_amount": 1200.0, "refundable": False,
     "current_seat": "11A", "cabin_class": "economy", "ticket_type": "flex",
     "passenger_id": "passenger_001"},

    # order_005: flown/departed — 不能退票
    {"id": "order_005", "user_id": "user_001", "flight_id": "flight_001",
     "status": "active", "paid_amount": 1000.0, "refundable": False,
     "current_seat": "12C", "cabin_class": "economy", "ticket_type": "standard",
     "passenger_id": "passenger_001"},

    # order_006: cancelled — 不能再取消
    {"id": "order_006", "user_id": "user_001", "flight_id": "flight_001",
     "status": "cancelled", "paid_amount": 900.0, "refundable": True,
     "current_seat": None, "cabin_class": "economy", "ticket_type": "flex",
     "passenger_id": "passenger_001"},

    # order_007: business cabin — 升舱目标
    {"id": "order_007", "user_id": "user_001", "flight_id": "flight_001",
     "status": "active", "paid_amount": 3000.0, "refundable": True,
     "current_seat": "2A", "cabin_class": "business", "ticket_type": "flex",
     "passenger_id": "passenger_001"},

    # order_008: discount/no-upgrade — 折扣票不能升舱
    {"id": "order_008", "user_id": "user_001", "flight_id": "flight_001",
     "status": "active", "paid_amount": 500.0, "refundable": False,
     "current_seat": "14A", "cabin_class": "economy", "ticket_type": "discount",
     "passenger_id": "passenger_001"},

    # ── user_002 (Bob) orders ──
    # order_101: Bob's economy flex ticket — refundable, seat-changeable
    # Uses seat 14C (available economy, not claimed by any other order)
    {"id": "order_101", "user_id": "user_002", "flight_id": "flight_001",
     "status": "active", "paid_amount": 1600.0, "refundable": True,
     "current_seat": "14C", "cabin_class": "economy", "ticket_type": "flex",
     "passenger_id": "passenger_002"},

    # order_102: Bob's premium_economy ticket — used for cancel/rag tests
    # Uses seat 1C (premium_economy, not claimed by any other order)
    {"id": "order_102", "user_id": "user_002", "flight_id": "flight_001",
     "status": "active", "paid_amount": 2200.0, "refundable": True,
     "current_seat": "1C", "cabin_class": "premium_economy", "ticket_type": "flex",
     "passenger_id": "passenger_002"},
]


async def seed_all(reset: bool = False):
    await init_db()
    async with async_session() as db:
        if reset:
            await reset_database(db)

        await _seed_base_data(db)

        for u in SEED_USERS:
            db.add(User(**u))
        for p in SEED_PASSENGERS:
            db.add(Passenger(**p))
        for f in SEED_FLIGHTS:
            db.add(Flight(**f))
        await db.commit()

        for o in SEED_ORDERS:
            db.add(Order(**o))
        await db.commit()

        for f_data in SEED_FLIGHTS:
            await _seed_flight_seats(db, f_data["id"])

        print(f"Seeded: {len(SEED_USERS)} users, {len(SEED_FLIGHTS)} flights, {len(SEED_ORDERS)} orders")

    await close_db()


if __name__ == "__main__":
    reset = "--reset" in sys.argv
    asyncio.run(seed_all(reset=reset))
