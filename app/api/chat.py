"""Chat 接口。"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.chat import ChatRequest, ChatResponse
from app.storage.database import get_db
from app.agent.loop import run_agent_loop
from app.agent.trace import TraceManager

router = APIRouter()


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest, db: AsyncSession = Depends(get_db)):
    trace_mgr = TraceManager(db, f"[user={req.user_id}] {req.message}")
    try:
        agent_result = await run_agent_loop(db, req.user_id, req.message, trace_mgr)
        answer = agent_result.final_answer
        status = trace_mgr.trace.status
    except Exception as e:
        answer = f"系统错误: {str(e)}"
        status = "failed"
        await trace_mgr.fail(answer)
    return ChatResponse(trace_id=trace_mgr.trace.id, answer=answer, status=status)
