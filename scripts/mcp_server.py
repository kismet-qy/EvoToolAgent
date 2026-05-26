"""EvoToolAgent MCP Server — safe stdio MCP server for external clients.

Exposes controlled airline tools:
  - airline_chat        (full Agent Runtime workflow)
  - get_order_info      (read-only)
  - get_flight_info     (read-only)
  - calculate_refund    (read-only)
  - search_flight_docs  (read-only RAG)

Dangerous write tools are NOT exposed directly:
  change_seat, cancel_order, execute_upgrade must go through
  airline_chat so pending confirmation, dialogue_focus,
  expiration, trace logging, and state verification are preserved.

Usage:
  python scripts/mcp_server.py

Configure via environment or .env as usual (DATABASE_URL, USE_REDIS_SESSION, etc.).
Works with default SQLite + MemorySessionStore out of the box.
"""

import asyncio
import json
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent


# ── One-time init ──────────────────────────────────────────────────────────

_server: Server | None = None
_runtime = None


def _get_runtime():
    global _runtime
    if _runtime is None:
        from app.agent.airline_runtime import AirlineCustomerServiceRuntime
        _runtime = AirlineCustomerServiceRuntime()
    return _runtime


async def _ensure_db():
    from app.storage.database import init_db
    await init_db()


# ── Safe read-only tool wrappers ───────────────────────────────────────────

async def _tool_get_order_info(arguments: dict) -> list[TextContent]:
    from app.storage.database import async_session
    from app.tools.base import TOOL_REGISTRY
    # ensure tool registration
    from app.tools import user_tool, flight_tool, order_tool, refund_tool, seat_tool, upgrade_tool  # noqa: F401
    order_id = arguments.get("order_id", "")
    if not order_id:
        return [TextContent(type="text", text=json.dumps({"error": "order_id is required"}, ensure_ascii=False))]
    async with async_session() as db:
        tool = TOOL_REGISTRY.get("get_order_info")
        if not tool:
            return [TextContent(type="text", text=json.dumps({"error": "get_order_info tool not found"}, ensure_ascii=False))]
        r = await tool.execute(db, order_id=order_id)
        if r.status == "ok" and r.data:
            data = dict(r.data) if hasattr(r.data, "items") else {"raw": str(r.data)}
            data["order_id"] = order_id
            return [TextContent(type="text", text=json.dumps(data, ensure_ascii=False, default=str))]
        return [TextContent(type="text", text=json.dumps({"order_id": order_id, "status": "not_found", "message": r.message}, ensure_ascii=False))]


async def _tool_get_flight_info(arguments: dict) -> list[TextContent]:
    from app.storage.database import async_session
    from app.tools.base import TOOL_REGISTRY
    from app.tools import user_tool, flight_tool, order_tool, refund_tool, seat_tool, upgrade_tool  # noqa: F401
    flight_id = arguments.get("flight_id")
    flight_no = arguments.get("flight_no")
    if not flight_id and not flight_no:
        return [TextContent(type="text", text=json.dumps({"error": "flight_id or flight_no is required"}, ensure_ascii=False))]
    async with async_session() as db:
        tool = TOOL_REGISTRY.get("get_flight_info")
        if not tool:
            return [TextContent(type="text", text=json.dumps({"error": "get_flight_info tool not found"}, ensure_ascii=False))]
        r = await tool.execute(db, flight_id=flight_id, flight_no=flight_no)
        if r.status == "ok" and r.data:
            data = dict(r.data) if hasattr(r.data, "items") else {"raw": str(r.data)}
            return [TextContent(type="text", text=json.dumps(data, ensure_ascii=False, default=str))]
        return [TextContent(type="text", text=json.dumps({"status": "not_found", "message": r.message}, ensure_ascii=False))]


async def _tool_calculate_refund(arguments: dict) -> list[TextContent]:
    from app.storage.database import async_session
    from app.tools.base import TOOL_REGISTRY
    from app.tools import user_tool, flight_tool, order_tool, refund_tool, seat_tool, upgrade_tool  # noqa: F401
    order_id = arguments.get("order_id", "")
    if not order_id:
        return [TextContent(type="text", text=json.dumps({"error": "order_id is required"}, ensure_ascii=False))]
    async with async_session() as db:
        tool = TOOL_REGISTRY.get("calculate_refund")
        if not tool:
            return [TextContent(type="text", text=json.dumps({"error": "calculate_refund tool not found"}, ensure_ascii=False))]
        r = await tool.execute(db, order_id=order_id)
        if r.status == "ok" and r.data:
            data = dict(r.data) if hasattr(r.data, "items") else {"raw": str(r.data)}
            data["order_id"] = order_id
            return [TextContent(type="text", text=json.dumps(data, ensure_ascii=False, default=str))]
        return [TextContent(type="text", text=json.dumps({"order_id": order_id, "status": "error", "message": r.message}, ensure_ascii=False))]


async def _tool_search_flight_docs(arguments: dict) -> list[TextContent]:
    query = arguments.get("query", "")
    top_k = arguments.get("top_k", 3)
    if not query:
        return [TextContent(type="text", text=json.dumps({"error": "query is required"}, ensure_ascii=False))]
    from app.rag.flight_retriever import search_flight_docs
    from app.rag.answer_builder import build_rag_answer
    chunks = search_flight_docs(query, top_k=top_k)
    result = build_rag_answer(query, chunks)
    return [TextContent(type="text", text=json.dumps({
        "query": query,
        "answer": result.get("answer", ""),
        "sources": result.get("sources", []),
        "route": "offline_flight_rag",
    }, ensure_ascii=False))]


async def _tool_airline_chat(arguments: dict) -> list[TextContent]:
    session_id = arguments.get("session_id", "")
    message = arguments.get("message", "")
    user_id = arguments.get("user_id", "user_001")
    if not session_id or not message:
        return [TextContent(type="text", text=json.dumps({"error": "session_id and message are required"}, ensure_ascii=False))]
    runtime = _get_runtime()
    try:
        result = await runtime.handle_message(
            message,
            session_state={
                "session_id": session_id,
                "user_id": user_id,
                "_skip_auto_seed": True,
            },
        )
    except Exception as e:
        return [TextContent(type="text", text=json.dumps({
            "error": str(e),
            "traceback": traceback.format_exc(),
        }, ensure_ascii=False))]
    return [TextContent(type="text", text=json.dumps({
        "answer": result.get("answer", ""),
        "route": result.get("route", ""),
        "workflow": result.get("workflow", ""),
        "intent_level": result.get("intent_level", ""),
        "pending_action": result.get("pending_action"),
        "write_action_executed": result.get("write_action_executed", False),
        "trace_id": result.get("trace_id", ""),
        "session_id": result.get("session_id", session_id),
    }, ensure_ascii=False, default=str))]


# ── MCP Server ─────────────────────────────────────────────────────────────

async def serve():
    global _server
    await _ensure_db()

    server = Server("evotoolagent")
    _server = server

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return [
            Tool(
                name="airline_chat",
                description="Send a user message to the controlled airline customer-service Agent Runtime. Use this for any multi-turn customer service request, especially refund/cancel, seat change, upgrade, ambiguous context, or confirmation flow. Dangerous writes are internally controlled by pending confirmation and dialogue state.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session ID for multi-turn conversation"},
                        "message": {"type": "string", "description": "User message in Chinese or English"},
                        "user_id": {"type": "string", "description": "User ID, default user_001"},
                    },
                    "required": ["session_id", "message"],
                },
            ),
            Tool(
                name="get_order_info",
                description="Read-only tool. Query airline order information by order_id. Does not modify any database state.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string", "description": "Order ID, e.g. order_001"},
                    },
                    "required": ["order_id"],
                },
            ),
            Tool(
                name="get_flight_info",
                description="Read-only tool. Query flight information by flight_id or flight_no. Does not modify any database state.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "flight_id": {"type": "string", "description": "Flight ID, e.g. flight_001"},
                        "flight_no": {"type": "string", "description": "Flight number, e.g. MU001"},
                    },
                },
            ),
            Tool(
                name="calculate_refund",
                description="Read-only tool. Calculate refund amount and fee for an order. This tool does NOT cancel the order.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string", "description": "Order ID, e.g. order_001"},
                    },
                    "required": ["order_id"],
                },
            ),
            Tool(
                name="search_flight_docs",
                description="Read-only tool. Search local/offline flight knowledge documents for meal, baggage, aircraft, delay, upgrade, refund, and policy-style questions.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search query, e.g. MU201 有餐食吗"},
                        "top_k": {"type": "integer", "description": "Number of results, default 3"},
                    },
                    "required": ["query"],
                },
            ),
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict) -> list[TextContent]:
        if name == "airline_chat":
            return await _tool_airline_chat(arguments)
        elif name == "get_order_info":
            return await _tool_get_order_info(arguments)
        elif name == "get_flight_info":
            return await _tool_get_flight_info(arguments)
        elif name == "calculate_refund":
            return await _tool_calculate_refund(arguments)
        elif name == "search_flight_docs":
            return await _tool_search_flight_docs(arguments)
        else:
            return [TextContent(type="text", text=json.dumps({"error": f"Unknown tool: {name}"}, ensure_ascii=False))]

    # Note: change_seat, cancel_order, execute_upgrade are intentionally NOT
    # registered. Dangerous write actions must go through airline_chat so
    # pending confirmation, dialogue_focus, expiration, trace logging, and
    # state verification are preserved.

    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(serve())
