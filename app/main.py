"""EvoToolAgent 应用入口 — FastAPI 服务器启动。"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.api import chat, tools, traces
from app.storage.database import init_db, close_db
from app.storage.database import async_session
from app.storage.seed import seed_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化数据库和 mock 数据，关闭时释放连接。"""
    await init_db()
    async with async_session() as db:
        await seed_database(db)
    yield
    await close_db()


app = FastAPI(
    title="EvoToolAgent",
    description="一个最小可运行的 Tool-use Agent 后端 MVP — 航空公司取消订单场景",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(chat.router, tags=["Chat"])
app.include_router(tools.router, tags=["Tools"])
app.include_router(traces.router, tags=["Traces"])


@app.get("/health")
async def health():
    return {"status": "ok"}
