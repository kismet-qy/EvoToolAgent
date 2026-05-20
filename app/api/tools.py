"""工具手动调用接口。"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.tool import ToolCallRequest, ToolCallResponse
from app.storage.database import get_db
from app.agent.executor import execute_tool

router = APIRouter()


@router.post("/tools/call", response_model=ToolCallResponse)
async def call_tool(req: ToolCallRequest, db: AsyncSession = Depends(get_db)):
    exec_result = await execute_tool(db, req.tool_name, req.tool_args)
    return ToolCallResponse(
        tool_name=req.tool_name,
        result=exec_result.tool_result.model_dump(),
        success=exec_result.tool_result.status == "ok",
    )
