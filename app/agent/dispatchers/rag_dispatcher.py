"""RAG dispatchers — extracted from airline_runtime.py.

All RAG paths are read-only. No tool execution, no pending creation.
"""

import re

from app.rag.flight_retriever import search_flight_docs
from app.rag.answer_builder import build_rag_answer
from app.storage.database import async_session
from app.storage.seed import seed_database


def _focus_label(focus: str | None) -> str:
    labels = {
        "meal": "餐食", "baggage": "行李", "aircraft": "机型",
        "delay": "延误", "upgrade": "升舱", "refund_rule": "退票规则",
        "general": "航班知识",
    }
    return labels.get(focus or "", "航班知识")


async def dispatch_rag_gated(runtime, message: str, target_flight_no: str) -> dict:
    """Call offline RAG for a safe, explicit flight_no knowledge query."""
    chunks = search_flight_docs(message, top_k=3)
    rag_result = build_rag_answer(message, chunks)

    return runtime._dispatch_result(
        answer=rag_result["answer"],
        workflow="rag", intent_level="query_only",
        tools_executed=[], tools_blocked=[], scenario="rag",
        policies_used=["offline_flight_knowledge_rag"],
        resolved_order_id=None, pending_action=None,
        write_action_executed=False, needs_clarification=False,
        grounded_state_summary={
            "_rag_answer_meta": {
                "target_flight_no": target_flight_no,
                "sources": rag_result.get("sources", []),
                "retrieved_chunks": [
                    {"chunk_id": c.get("chunk_id", ""), "score": c.get("score", 0)}
                    for c in rag_result.get("retrieved_chunks", [])[:5]
                ],
                "validation": rag_result.get("validation"),
                "reflection_applied": rag_result.get("reflection_applied", False),
            }
        },
    )


async def dispatch_order_aware_rag(
    runtime, message: str, gate_result: dict, session: dict, normalized: dict
) -> dict:
    """Returns {"rag_called": bool, "result": dict, "resolved_flight_no": str|None}."""
    """Resolve order_id -> flight_no, then call offline RAG."""
    order_id = gate_result["order_id"]
    knowledge_focus = gate_result.get("knowledge_focus", "general")
    order_resolve_result = {"order_id": order_id, "flight_id": None, "status": "error"}
    flight_resolve_result = {"flight_id": None, "flight_no": None, "status": "error"}
    resolved_flight_no = None

    try:
        async with async_session() as db:
            if session.get("current_user_turn", 1) <= 1 and not session.get("_skip_auto_seed"):
                await seed_database(db, session.get("initial_state_id", "success_active_refundable"))
                session["_db_seeded_this_turn"] = True

            from app.tools.base import TOOL_REGISTRY
            order_tool = TOOL_REGISTRY.get("get_order_info")
            if order_tool:
                r = await order_tool.execute(db, order_id=order_id)
                if r.status == "ok" and r.data:
                    # V4.4: user isolation — deny if order belongs to another user
                    order_user_id = r.data.get("user_id") if isinstance(r.data, dict) else None
                    current_user_id = session.get("user_id", "")
                    if order_user_id and current_user_id and order_user_id != current_user_id:
                        order_resolve_result["status"] = "denied: user mismatch"
                        raise PermissionError(f"order {order_id} belongs to {order_user_id}, not {current_user_id}")
                    flight_id = r.data.get("flight_id")
                    order_resolve_result["flight_id"] = flight_id
                    order_resolve_result["status"] = "ok"
                    if flight_id:
                        flight_resolve_result["flight_id"] = flight_id
                        flight_tool = TOOL_REGISTRY.get("get_flight_info")
                        if flight_tool:
                            fr = await flight_tool.execute(db, flight_id=flight_id)
                            if fr.status == "ok" and fr.data:
                                resolved_flight_no = fr.data.get("flight_no")
                                flight_resolve_result["flight_no"] = resolved_flight_no
                                flight_resolve_result["status"] = "ok"
    except Exception as e:
        order_resolve_result["status"] = f"error: {str(e)[:100]}"

    # Order not found or user mismatch
    if order_resolve_result["status"] != "ok":
        return {
            "rag_called": False,
            "result": runtime._dispatch_result(
                answer=f"订单 {order_id} 不存在或不属于您的账户。",
                workflow="order_flight", intent_level="query_only",
                tools_executed=[], tools_blocked=[], scenario="order_aware_rag_denied",
                resolved_order_id=order_id, pending_action=None,
                write_action_executed=False, policies_used=[],
                grounded_state_summary={"_order_rag_order_resolve": order_resolve_result},
            ),
            "resolved_flight_no": None,
        }  # (result, flight_no)

    # Flight not found
    if not resolved_flight_no:
        return {
            "rag_called": False,
            "result": runtime._dispatch_result(
                answer=f"已查询到订单 {order_id}，但无法解析对应的航班信息。",
                workflow="order_flight", intent_level="query_only",
                tools_executed=["get_order_info"], tools_blocked=[],
                scenario="order_aware_rag_denied", resolved_order_id=order_id,
                pending_action=None, write_action_executed=False, policies_used=[],
                grounded_state_summary={
                    "_order_rag_order_resolve": order_resolve_result,
                    "_order_rag_flight_resolve": flight_resolve_result,
                },
            ),
            "resolved_flight_no": None,
        }

    # Check RAG index
    from app.routing.rag_gate import _flight_no_in_rag_index
    if not _flight_no_in_rag_index(resolved_flight_no):
        focus_label = _focus_label(knowledge_focus)
        return {
            "rag_called": False,
            "result": runtime._dispatch_result(
                answer=f"已查询到订单 {order_id} 对应航班为 {resolved_flight_no}，但当前离线知识库没有该航班的{focus_label}资料。",
                workflow="order_flight", intent_level="query_only",
                tools_executed=["get_order_info", "get_flight_info"], tools_blocked=[],
                scenario="order_aware_rag_denied", resolved_order_id=order_id,
                pending_action=None, write_action_executed=False, policies_used=[],
                grounded_state_summary={
                    "_order_rag_order_resolve": order_resolve_result,
                    "_order_rag_flight_resolve": flight_resolve_result,
                },
            ),
            "resolved_flight_no": None,
        }

    # Call RAG
    rag_query = f"{resolved_flight_no} {message}"
    chunks = search_flight_docs(rag_query, top_k=3)
    rag_result = build_rag_answer(rag_query, chunks)

    focus_label = _focus_label(knowledge_focus)
    raw_answer = rag_result.get("answer", "")
    sources = rag_result.get("sources", [])
    chunks_out = rag_result.get("retrieved_chunks", [])
    source_line = ""
    if chunks_out:
        c = chunks_out[0]
        source_line = f"来源：{c.get('source_file', 'flight_knowledge_20.pdf')} 第 {c.get('page', '?')} 页"
    elif sources:
        s = sources[0]
        source_line = f"来源：{s.get('source', 'flight_knowledge_20.pdf')}"
    prefix = f"根据订单 {order_id} 关联的航班 {resolved_flight_no}，{focus_label}信息如下："
    answer = "\n".join([prefix, "", raw_answer, "", source_line]) if source_line else "\n".join([prefix, "", raw_answer])

    result = runtime._dispatch_result(
        answer=answer, workflow="rag", intent_level="query_only",
        tools_executed=["get_order_info", "get_flight_info"], tools_blocked=[],
        scenario="order_aware_rag", policies_used=["order_aware_offline_flight_rag"],
        resolved_order_id=order_id, pending_action=None,
        write_action_executed=False, needs_clarification=False,
        grounded_state_summary={
            "_rag_answer_meta": {
                "target_flight_no": resolved_flight_no,
                "sources": rag_result.get("sources", []),
                "retrieved_chunks": [
                    {"chunk_id": c.get("chunk_id", ""), "score": c.get("score", 0)}
                    for c in chunks_out[:5]
                ],
                "validation": rag_result.get("validation"),
                "reflection_applied": rag_result.get("reflection_applied", False),
            },
            "_order_rag_order_resolve": order_resolve_result,
            "_order_rag_flight_resolve": flight_resolve_result,
        },
    )
    return {
        "rag_called": True,
        "result": result,
        "resolved_flight_no": resolved_flight_no,
    }
