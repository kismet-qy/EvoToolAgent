"""Trace 记录管理。"""
from sqlalchemy.ext.asyncio import AsyncSession
from app.storage.models import Trace, TraceStep


class TraceManager:
    def __init__(self, db: AsyncSession, user_input: str):
        self.db = db
        self.trace = Trace(user_input=user_input, status="running")
        self._step_count = 0

    async def save_trace(self):
        self.db.add(self.trace)
        await self.db.commit()
        await self.db.refresh(self.trace)

    async def add_step(self, tool_name=None, tool_args=None, tool_result=None,
                       policy_passed=None, policy_reason=None, error_message=None):
        self._step_count += 1
        step = TraceStep(
            trace_id=self.trace.id,
            step_index=self._step_count,
            tool_name=tool_name,
            tool_args=tool_args,
            tool_result=tool_result,
            policy_passed=policy_passed,
            policy_reason=policy_reason,
            error_message=error_message,
        )
        self.db.add(step)

    async def finish(self, final_answer: str, status: str):
        self.trace.final_answer = final_answer
        self.trace.status = status
        await self.db.commit()

    async def fail(self, error_message: str):
        self.trace.final_answer = error_message
        self.trace.status = "failed"
        await self.add_step(error_message=error_message)
        await self.db.commit()
