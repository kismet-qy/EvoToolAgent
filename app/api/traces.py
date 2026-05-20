"""Trace 查询接口。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.schemas.trace import TraceOut, TraceStepOut
from app.storage.database import get_db
from app.storage.models import Trace

router = APIRouter()


@router.get("/traces/{trace_id}", response_model=TraceOut)
async def get_trace(trace_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Trace).where(Trace.id == trace_id).options(selectinload(Trace.steps))
    )
    trace = result.scalar_one_or_none()
    if not trace:
        raise HTTPException(status_code=404, detail=f"Trace {trace_id} 不存在")
    return TraceOut(
        id=trace.id,
        user_input=trace.user_input,
        final_answer=trace.final_answer,
        status=trace.status,
        created_at=trace.created_at,
        steps=[
            TraceStepOut(
                step_index=s.step_index,
                tool_name=s.tool_name,
                tool_args=s.tool_args,
                tool_result=s.tool_result,
                policy_passed=s.policy_passed,
                policy_reason=s.policy_reason,
                error_message=s.error_message,
                created_at=s.created_at,
            )
            for s in (trace.steps or [])
        ],
    )
