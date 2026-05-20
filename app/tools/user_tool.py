"""查询用户信息的工具。"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.tools.base import ToolBase, ToolResult, register_tool
from app.storage.models import User
from pydantic import BaseModel


class GetUserInfoResult(BaseModel):
    user_id: str
    name: str
    email: str


class GetUserInfoTool(ToolBase):
    name = "get_user_info"
    description = "查询用户基本信息。参数: user_id (string)。返回: user_id, name, email。"

    async def execute(self, db: AsyncSession, **kwargs) -> ToolResult:
        user_id = kwargs.get("user_id", "")
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            return ToolResult(status="error", message=f"用户 {user_id} 不存在")
        return ToolResult(
            status="ok",
            data=GetUserInfoResult(
                user_id=user.id, name=user.name, email=user.email
            ).model_dump(),
        )


get_user_info_tool = GetUserInfoTool()
register_tool(get_user_info_tool)
