"""EvoToolAgent 应用入口 — FastAPI 服务器启动。"""

import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.api import chat, tools, traces, rag, routing, health
from app.storage.database import init_db, close_db
from app.storage.database import async_session
from app.storage.seed import seed_database
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    if settings.AUTO_SEED_ON_STARTUP:
        async with async_session() as db:
            await seed_database(db)
    yield
    await close_db()


app = FastAPI(
    title="EvoToolAgent",
    description="航空客服 Tool-use Agent — V2.0 场景规划 + 策略检索 + 聊天界面",
    version="2.0.0",
    lifespan=lifespan,
)

app.include_router(chat.router, tags=["Chat"])
app.include_router(tools.router, tags=["Tools"])
app.include_router(traces.router, tags=["Traces"])
app.include_router(rag.router, tags=["RAG"])
app.include_router(routing.router, tags=["Routing"])
app.include_router(health.router, tags=["Health"])

# 静态文件 — 聊天界面
_static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(_static_dir):
    app.mount("/static", StaticFiles(directory=_static_dir), name="static")


@app.get("/")
async def root():
    """返回聊天界面。"""
    index_path = os.path.join(os.path.dirname(__file__), "static", "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "EvoToolAgent V2.0 — 请访问 /static/index.html"}


@app.get("/health")
async def health():
    return {"status": "ok"}
