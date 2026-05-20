"""数据库 ORM 模型定义。"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from app.storage.database import Base


def gen_id() -> str:
    return uuid.uuid4().hex[:12]


def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=gen_id)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False)


class Flight(Base):
    __tablename__ = "flights"
    id = Column(String, primary_key=True, default=gen_id)
    flight_no = Column(String, nullable=False)
    origin = Column(String, nullable=False)
    destination = Column(String, nullable=False)
    departure_time = Column(DateTime, nullable=False)
    status = Column(String, nullable=False, default="scheduled")


class Order(Base):
    __tablename__ = "orders"
    id = Column(String, primary_key=True, default=gen_id)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    flight_id = Column(String, ForeignKey("flights.id"), nullable=False)
    status = Column(String, nullable=False, default="active")
    paid_amount = Column(Float, nullable=False)
    refundable = Column(Boolean, nullable=False, default=True)
    user = relationship("User")
    flight = relationship("Flight")


class Refund(Base):
    __tablename__ = "refunds"
    id = Column(String, primary_key=True, default=gen_id)
    order_id = Column(String, ForeignKey("orders.id"), nullable=False)
    amount = Column(Float, nullable=False)
    status = Column(String, nullable=False, default="pending")
    order = relationship("Order")


class Trace(Base):
    __tablename__ = "traces"
    id = Column(String, primary_key=True, default=gen_id)
    user_input = Column(Text, nullable=False)
    final_answer = Column(Text, nullable=True)
    status = Column(String, nullable=False, default="running")
    created_at = Column(DateTime, default=now_utc)
    steps = relationship("TraceStep", back_populates="trace", order_by="TraceStep.step_index")


class TraceStep(Base):
    __tablename__ = "trace_steps"
    id = Column(String, primary_key=True, default=gen_id)
    trace_id = Column(String, ForeignKey("traces.id"), nullable=False)
    step_index = Column(Integer, nullable=False)
    tool_name = Column(String, nullable=True)
    tool_args = Column(JSON, nullable=True)
    tool_result = Column(JSON, nullable=True)
    policy_passed = Column(Boolean, nullable=True)
    policy_reason = Column(String, nullable=True)
    error_message = Column(String, nullable=True)
    created_at = Column(DateTime, default=now_utc)
    trace = relationship("Trace", back_populates="steps")
