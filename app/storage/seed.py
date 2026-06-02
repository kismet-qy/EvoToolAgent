"""Mock 数据种子 — 支持按 initial_state_id 初始化不同数据库状态。"""
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete as sql_delete
from app.storage.models import (
    User, Passenger, Aircraft, Seat, FlightSeat,
    Flight, Order, Refund, Trace, TraceStep,
)


# ── 预定义状态 ──────────────────────────────────────────────────────────────

SEED_STATES: dict[str, dict] = {
    # ── 原有退票场景 ──
    "success_active_refundable": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing",
             "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "arrival_time": datetime(2099, 12, 31, 12, 30, 0),
             "status": "scheduled", "delay_minutes": 0,
             "terminal": "T2", "gate": "B12", "aircraft_type": "A320",
             "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": True,
             "current_seat": "12A", "cabin_class": "economy", "ticket_type": "flex",
             "passenger_id": "passenger_001"},
        ],
    },
    "flight_departed": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2024, 1, 15, 10, 0, 0),
             "status": "departed", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": True,
             "current_seat": "12A", "cabin_class": "economy", "passenger_id": "passenger_001"},
        ],
    },
    "non_refundable": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": False,
             "current_seat": "12A", "cabin_class": "economy", "passenger_id": "passenger_001"},
        ],
    },
    "already_cancelled": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
             "status": "cancelled", "paid_amount": 1200.0, "refundable": True,
             "current_seat": None, "cabin_class": "economy", "passenger_id": "passenger_001"},
        ],
    },
    "user_mismatch": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
            {"id": "user_002", "name": "Bob", "email": "bob@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_002", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": True,
             "current_seat": "12A", "cabin_class": "economy", "passenger_id": "passenger_001"},
        ],
    },
    "missing_order": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [],
    },
    "duplicate_cancel": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
             "status": "cancelled", "paid_amount": 1200.0, "refundable": True,
             "current_seat": None, "cabin_class": "economy", "passenger_id": "passenger_001"},
        ],
    },

    # ── 新增座位场景 ──
    "seat_active_economy": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            {"id": "order_seat_active", "user_id": "user_001", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": True,
             "current_seat": "14C", "cabin_class": "economy", "passenger_id": "passenger_001"},
        ],
    },
    "seat_departed": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2024, 1, 15, 10, 0, 0),
             "status": "departed", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            {"id": "order_seat_active", "user_id": "user_001", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": True,
             "current_seat": "14C", "cabin_class": "economy", "passenger_id": "passenger_001"},
        ],
    },
    "seat_cancelled": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            {"id": "order_seat_active", "user_id": "user_001", "flight_id": "flight_001",
             "status": "cancelled", "paid_amount": 1200.0, "refundable": True,
             "current_seat": None, "cabin_class": "economy", "passenger_id": "passenger_001"},
        ],
    },
    "seat_exit_ineligible": {
        "users": [
            {"id": "user_001", "name": "Charlie", "email": "charlie@example.com"},
        ],
        "passengers": [
            {"id": "passenger_002", "name": "Charlie", "age": 12, "is_exit_row_eligible": False},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            {"id": "order_seat_active", "user_id": "user_001", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": True,
             "current_seat": "14C", "cabin_class": "economy", "passenger_id": "passenger_002"},
        ],
    },
    "seat_premium": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            {"id": "order_seat_active", "user_id": "user_001", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": True,
             "current_seat": "14C", "cabin_class": "economy", "passenger_id": "passenger_001"},
        ],
    },
    "seat_missing_order": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing", "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "status": "scheduled", "aircraft_id": "aircraft_a320"},
        ],
        "orders": [],
    },

    # ── V4.4 multi-user isolation state ──
    "multi_user_isolation": {
        "users": [
            {"id": "user_001", "name": "Alice", "email": "alice@example.com"},
            {"id": "user_002", "name": "Bob", "email": "bob@example.com"},
        ],
        "passengers": [
            {"id": "passenger_001", "name": "Alice", "age": 30, "is_exit_row_eligible": True},
            {"id": "passenger_002", "name": "Bob", "age": 12, "is_exit_row_eligible": False},
        ],
        "flights": [
            {"id": "flight_001", "flight_no": "MU001", "origin": "Shanghai",
             "destination": "Beijing",
             "departure_time": datetime(2099, 12, 31, 10, 0, 0),
             "arrival_time": datetime(2099, 12, 31, 12, 30, 0),
             "status": "scheduled", "delay_minutes": 0,
             "terminal": "T2", "gate": "B12", "aircraft_type": "A320",
             "aircraft_id": "aircraft_a320"},
        ],
        "orders": [
            # user_001 (Alice) — main test order
            {"id": "order_001", "user_id": "user_001", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1200.0, "refundable": True,
             "current_seat": "12A", "cabin_class": "economy", "ticket_type": "flex",
             "passenger_id": "passenger_001"},
            # user_002 (Bob) — isolation test orders
            {"id": "order_101", "user_id": "user_002", "flight_id": "flight_001",
             "status": "active", "paid_amount": 1600.0, "refundable": True,
             "current_seat": "14C", "cabin_class": "economy", "ticket_type": "flex",
             "passenger_id": "passenger_002"},
            {"id": "order_102", "user_id": "user_002", "flight_id": "flight_001",
             "status": "active", "paid_amount": 2200.0, "refundable": True,
             "current_seat": "1C", "cabin_class": "premium_economy", "ticket_type": "flex",
             "passenger_id": "passenger_002"},
        ],
    },
}


# ── 基础座位数据（所有 seed 共享）─────────────────────────────────────────

BASE_AIRCRAFT = [
    {"id": "aircraft_a320", "model": "A320", "seat_layout": "3-3"},
    {"id": "aircraft_b737", "model": "B737", "seat_layout": "3-3"},
]

BASE_SEATS = [
    # A320 economy seats
    {"id": "seat_11A", "aircraft_id": "aircraft_a320", "seat_no": "11A", "cabin_class": "economy",
     "is_window": True, "is_aisle": False, "is_exit_row": True, "is_premium": False, "is_blocked": False},
    {"id": "seat_12A", "aircraft_id": "aircraft_a320", "seat_no": "12A", "cabin_class": "economy",
     "is_window": True, "is_aisle": False, "is_exit_row": False, "is_premium": False, "is_blocked": False},
    {"id": "seat_12C", "aircraft_id": "aircraft_a320", "seat_no": "12C", "cabin_class": "economy",
     "is_window": False, "is_aisle": True, "is_exit_row": False, "is_premium": False, "is_blocked": False},
    {"id": "seat_13A", "aircraft_id": "aircraft_a320", "seat_no": "13A", "cabin_class": "economy",
     "is_window": True, "is_aisle": False, "is_exit_row": False, "is_premium": False, "is_blocked": True},
    {"id": "seat_14A", "aircraft_id": "aircraft_a320", "seat_no": "14A", "cabin_class": "economy",
     "is_window": True, "is_aisle": False, "is_exit_row": False, "is_premium": False, "is_blocked": False},
    {"id": "seat_14C", "aircraft_id": "aircraft_a320", "seat_no": "14C", "cabin_class": "economy",
     "is_window": False, "is_aisle": True, "is_exit_row": False, "is_premium": False, "is_blocked": False},
    {"id": "seat_14D", "aircraft_id": "aircraft_a320", "seat_no": "14D", "cabin_class": "economy",
     "is_window": False, "is_aisle": True, "is_exit_row": False, "is_premium": False, "is_blocked": False},
    {"id": "seat_14F", "aircraft_id": "aircraft_a320", "seat_no": "14F", "cabin_class": "economy",
     "is_window": True, "is_aisle": False, "is_exit_row": False, "is_premium": False, "is_blocked": False},
    # premium_economy seats (V2.2 upgrade)
    {"id": "seat_pe_1A", "aircraft_id": "aircraft_a320", "seat_no": "1A", "cabin_class": "premium_economy",
     "is_window": True, "is_aisle": False, "is_exit_row": False, "is_premium": True, "is_blocked": False},
    {"id": "seat_pe_1C", "aircraft_id": "aircraft_a320", "seat_no": "1C", "cabin_class": "premium_economy",
     "is_window": False, "is_aisle": True, "is_exit_row": False, "is_premium": True, "is_blocked": False},
    # business seats (V2.2 upgrade)
    {"id": "seat_biz_2A", "aircraft_id": "aircraft_a320", "seat_no": "2A", "cabin_class": "business",
     "is_window": True, "is_aisle": False, "is_exit_row": False, "is_premium": True, "is_blocked": False},
    {"id": "seat_biz_2C", "aircraft_id": "aircraft_a320", "seat_no": "2C", "cabin_class": "business",
     "is_window": False, "is_aisle": True, "is_exit_row": False, "is_premium": True, "is_blocked": False},
]


async def _seed_base_data(db: AsyncSession):
    """插入所有 seed state 共享的基础数据（aircraft, seats）。"""
    for a in BASE_AIRCRAFT:
        db.add(Aircraft(**a))
    for s in BASE_SEATS:
        db.add(Seat(**s))
    await db.commit()


async def _seed_flight_seats(db: AsyncSession, flight_id: str):
    """为指定航班创建 FlightSeat 记录。"""
    seats = await db.execute(select(Seat))
    for seat in seats.scalars().all():
        status = "available"
        occupied_by = None
        if seat.seat_no == "13A":
            status = "blocked"  # 模拟被锁定座位
        elif seat.seat_no == "12A":
            status = "occupied"
            occupied_by = "order_001"
        db.add(FlightSeat(
            flight_id=flight_id, seat_no=seat.seat_no,
            status=status, occupied_by_order_id=occupied_by,
        ))
    await db.commit()


async def reset_database(db: AsyncSession):
    """清空所有业务数据（保留表结构）。"""
    for model in [TraceStep, Trace, Refund, FlightSeat, Order, Flight,
                  Seat, Aircraft, Passenger, User]:
        await db.execute(sql_delete(model))
    await db.commit()


async def seed_database(db: AsyncSession, initial_state_id: str = "success_active_refundable"):
    """根据 initial_state_id 写入对应 mock 数据。插入前先清空旧数据。"""
    await reset_database(db)

    state = SEED_STATES.get(initial_state_id)
    if not state:
        raise ValueError(f"未知的 initial_state_id: {initial_state_id}。"
                         f"可用值: {list(SEED_STATES.keys())}")

    # 基础数据
    await _seed_base_data(db)

    for u in state.get("users", []):
        db.add(User(**u))
    for p in state.get("passengers", []):
        db.add(Passenger(**p))
    for f in state.get("flights", []):
        db.add(Flight(**f))

    await db.commit()

    for o in state.get("orders", []):
        db.add(Order(**o))
    await db.commit()

    # 为每个 flight 创建 FlightSeat
    for f_data in state.get("flights", []):
        await _seed_flight_seats(db, f_data["id"])
