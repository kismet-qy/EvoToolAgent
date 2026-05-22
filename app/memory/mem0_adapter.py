"""Mem0 Memory Adapter — V2.0.3.1: searchable memory text + multi-query fallback + diagnostics.

Mem0 是 advisory memory only。DB/工具结果是 source of truth。
"""

import os
import json
from typing import Any

# ═══════════════════════════════════════════════════════════════════════════════
# 防御性导入
# ═══════════════════════════════════════════════════════════════════════════════

_MEM0_IMPORT_OK = False
_Memory = None
_MemoryClient = None
_IMPORT_DIAG: list[str] = []

try:
    import mem0
    _MEM0_IMPORT_OK = True
    _IMPORT_DIAG.append(f"mem0ai v{getattr(mem0, '__version__', '?')} import OK")
except ImportError:
    _IMPORT_DIAG.append("mem0 未安装（pip install mem0ai）")

if _MEM0_IMPORT_OK:
    try:
        _Memory = mem0.Memory
        _MemoryClient = mem0.MemoryClient
    except AttributeError as e:
        _IMPORT_DIAG.append(f"类获取失败: {e}")


# ═══════════════════════════════════════════════════════════════════════════════
# Searchable memory text builder
# ═══════════════════════════════════════════════════════════════════════════════

def _build_searchable_text(event_type: str, fields: dict) -> str:
    """构建 Mem0 可搜索的自然语言记忆文本，包含所有关键字段。"""
    sid = fields.get("session_id", "")
    uid = fields.get("user_id", "")
    prefix = f"In session {sid} for user {uid}, "

    if event_type == "order_resolved":
        oid = fields.get("order_id", "")
        fid = fields.get("flight_id", "")
        origin = fields.get("origin", "")
        dest = fields.get("destination", "")
        flight_no = fields.get("flight_no", "")
        wf = fields.get("workflow", "")
        parts = [f"current resolved order is {oid}", f"workflow is {wf}"]
        if flight_no:
            parts.append(f"flight is {flight_no}")
        if origin and dest:
            parts.append(f"from {origin} to {dest}")
        if fid:
            parts.append(f"flight_id is {fid}")
        return prefix + ", ".join(parts) + "."

    if event_type == "seat_options_shown":
        oid = fields.get("order_id", "")
        seats = fields.get("available_seats", "")
        rec = fields.get("recommended_seat", "")
        prefs = fields.get("seat_preferences", "")
        parts = [f"seat workflow for order {oid}"]
        if seats:
            parts.append(f"showed available seats {seats}")
        if rec:
            parts.append(f"recommended {rec}")
        if prefs:
            prefs_str = json.dumps(prefs, ensure_ascii=False) if isinstance(prefs, dict) else str(prefs)
            parts.append(f"user seat preferences {prefs_str}")
        return prefix + ", ".join(parts) + "."

    if event_type == "refund_calculated":
        oid = fields.get("order_id", "")
        amt = fields.get("refund_amount", "")
        parts = [f"refund workflow for order {oid}", f"refund was calculated"]
        if amt:
            parts.append(f"refund amount {amt}")
        return prefix + ", ".join(parts) + "."

    if event_type == "policy_retrieved":
        ptype = fields.get("policy_type", "")
        return prefix + f"policy retrieved for {ptype}."

    if event_type == "pending_action_created":
        action = fields.get("action", "")
        oid = fields.get("order_id", "")
        return prefix + f"pending action {action} created for order {oid}, waiting for user confirmation."

    if event_type == "sensitive_tool_executed":
        tool = fields.get("tool", "")
        oid = fields.get("order_id", "")
        return prefix + f"sensitive tool {tool} was executed for order {oid}."

    if event_type == "sensitive_tool_blocked":
        tool = fields.get("tool", "")
        oid = fields.get("order_id", "")
        reason = fields.get("block_reason", "")
        parts = [f"sensitive tool {tool} was blocked for order {oid}"]
        if reason:
            parts.append(f"reason: {reason}")
        return prefix + ", ".join(parts) + "."

    if event_type == "unsupported_capability":
        cap = fields.get("capability", "")
        oid = fields.get("order_id", "")
        parts = [f"requested capability {cap} is unsupported"]
        if oid:
            parts.append(f"order {oid}")
        return prefix + ", ".join(parts) + "."

    if event_type == "conversation_turn":
        route = fields.get("route", "")
        wf = fields.get("workflow", "")
        parts = [f"conversation turn", f"route {route}", f"workflow {wf}"]
        oid = fields.get("order_id")
        if oid:
            parts.append(f"order {oid}")
        return prefix + ", ".join(parts) + "."

    # generic fallback
    return prefix + f"event {event_type}: " + json.dumps(fields, ensure_ascii=False, default=str)


# ═══════════════════════════════════════════════════════════════════════════════
# Adapter
# ═══════════════════════════════════════════════════════════════════════════════

class Mem0MemoryAdapter:

    def __init__(self, llm_api_key: str = "", llm_base_url: str = "", mem0_api_key: str = ""):
        self._available = False
        self._client: Any = None
        self._init_error: str = ""
        self._provider_mode = "unavailable"

        # Diagnostics trackers
        self._last_add_success: bool | None = None
        self._last_add_error: str = ""
        self._last_search_success: bool | None = None
        self._last_search_error: str = ""
        self._raw_hits_count: int = 0
        self._parsed_hits_count: int = 0

        if not _MEM0_IMPORT_OK:
            self._init_error = _IMPORT_DIAG[-1]
            return

        api_key = mem0_api_key or os.environ.get("MEM0_API_KEY", "")
        if not api_key:
            api_key = llm_api_key or os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
            base_url = llm_base_url or os.environ.get("LLM_BASE_URL") or os.environ.get("OPENAI_BASE_URL", "")
            if api_key and not os.environ.get("OPENAI_API_KEY"):
                os.environ["OPENAI_API_KEY"] = api_key
            if base_url and not os.environ.get("OPENAI_BASE_URL"):
                os.environ["OPENAI_BASE_URL"] = base_url

        try:
            if mem0_api_key or os.environ.get("MEM0_API_KEY"):
                if _MemoryClient is None:
                    raise RuntimeError("MemoryClient 类不可用")
                self._client = _MemoryClient(api_key=api_key or os.environ.get("MEM0_API_KEY", ""))
                self._provider_mode = "hosted"
            else:
                if _Memory is None:
                    raise RuntimeError("Memory 类不可用")
                self._client = _Memory()
                self._provider_mode = "oss"
            self._available = True
        except Exception as e:
            self._available = False
            self._init_error = f"{type(e).__name__}: {e}"

    def is_available(self) -> bool:
        return self._available and self._client is not None

    def get_diagnostics(self) -> dict:
        return {
            "available": self._available,
            "provider_mode": self._provider_mode,
            "import_ok": _MEM0_IMPORT_OK,
            "has_api_key": bool(os.environ.get("OPENAI_API_KEY") or os.environ.get("MEM0_API_KEY")),
            "import_diag": _IMPORT_DIAG,
            "init_error": self._init_error,
            "last_add_success": self._last_add_success,
            "last_add_error": self._last_add_error,
            "last_search_success": self._last_search_success,
            "last_search_error": self._last_search_error,
            "raw_hits_count": self._raw_hits_count,
            "parsed_hits_count": self._parsed_hits_count,
        }

    # ── Add (write) API ───────────────────────────────────────────────────────

    def add_turn(self, user_id: str, session_id: str, user_message: str,
                 assistant_message: str, metadata: dict | None = None) -> None:
        if not self.is_available():
            return
        try:
            meta = metadata or {}
            self._do_add(
                user_message, user_id, session_id,
                event_type="conversation_turn",
                extra_meta=meta,
            )
            self._do_add(
                f"[assistant] {assistant_message[:400]}", user_id, session_id,
                event_type="assistant_response",
                extra_meta=meta,
            )
            self._last_add_success = True
            self._last_add_error = ""
        except Exception as e:
            self._last_add_success = False
            self._last_add_error = str(e)[:200]

    def add_event(self, user_id: str, session_id: str, event: dict) -> None:
        if not self.is_available():
            return
        try:
            evt_type = event.get("event_type", "generic")

            # Build searchable text
            fields = {
                "session_id": session_id, "user_id": user_id,
                "order_id": event.get("order_id"),
                "flight_id": event.get("flight_id"),
                "flight_no": event.get("flight_no"),
                "origin": event.get("origin"),
                "destination": event.get("destination"),
                "workflow": event.get("workflow"),
                "route": event.get("route"),
                "action_type": event.get("action_type"),
                "available_seats": event.get("available_seats"),
                "recommended_seat": event.get("recommended_seat"),
                "seat_preferences": event.get("seat_preferences"),
                "refund_amount": event.get("refund_amount"),
                "policy_type": event.get("policy_type"),
                "action": event.get("action"),
                "tool": event.get("tool"),
                "block_reason": event.get("block_reason"),
                "capability": event.get("capability"),
            }
            memory_text = _build_searchable_text(evt_type, fields)

            extra_meta = {k: v for k, v in fields.items() if v is not None and k not in ("session_id", "user_id")}
            self._do_add(memory_text, user_id, session_id, event_type=evt_type, extra_meta=extra_meta)
            self._last_add_success = True
            self._last_add_error = ""
        except Exception as e:
            self._last_add_success = False
            self._last_add_error = str(e)[:200]

    def _do_add(self, text: str, user_id: str, session_id: str, event_type: str = "",
                extra_meta: dict | None = None):
        meta = {"session_id": session_id, "event_type": event_type}
        if extra_meta:
            meta.update(extra_meta)
        self._client.add(text, user_id=user_id, metadata=meta)

    # ── Search API ────────────────────────────────────────────────────────────

    def search(self, user_id: str, session_id: str, query: str, limit: int = 5) -> list[dict]:
        if not self.is_available():
            return [], 0

        all_hits = []
        raw_count = 0

        # Query 1: original message
        hits, raw = self._try_search(query, user_id, limit)
        all_hits.extend(hits)
        raw_count += raw

        # If few hits, try enriched queries
        if len(all_hits) < 2:
            # Query 2: session-scoped context search
            enriched = f"{session_id} {user_id} {query}"
            hits2, raw2 = self._try_search(enriched, user_id, limit)
            for h in hits2:
                if not _hit_in_list(h, all_hits):
                    all_hits.append(h)
            raw_count += raw2

        if len(all_hits) < 2:
            # Query 3: implicit reference detection
            if _has_implicit_order_ref(query):
                contextual = f"current resolved order recent order flight {session_id} {user_id}"
                hits3, raw3 = self._try_search(contextual, user_id, limit)
                for h in hits3:
                    if not _hit_in_list(h, all_hits):
                        all_hits.append(h)
                raw_count += raw3

        if len(all_hits) < 2:
            # Query 4: seat follow-up
            if _is_seat_followup(query):
                contextual = f"seat options recommended seat window aisle middle fee {session_id} {user_id}"
                hits4, raw4 = self._try_search(contextual, user_id, limit)
                for h in hits4:
                    if not _hit_in_list(h, all_hits):
                        all_hits.append(h)
                raw_count += raw4

        if len(all_hits) < 2:
            # Query 5: upgrade / unsupported
            if _is_upgrade_query(query):
                contextual = f"upgrade quote unsupported capability flight order {session_id} {user_id}"
                hits5, raw5 = self._try_search(contextual, user_id, limit)
                for h in hits5:
                    if not _hit_in_list(h, all_hits):
                        all_hits.append(h)
                raw_count += raw5

        if len(all_hits) < 2:
            # Query 6: refund/fee followup
            if _is_refund_followup(query):
                contextual = f"refund cancel policy calculated amount {session_id} {user_id}"
                hits6, raw6 = self._try_search(contextual, user_id, limit)
                for h in hits6:
                    if not _hit_in_list(h, all_hits):
                        all_hits.append(h)
                raw_count += raw6

        self._raw_hits_count = raw_count
        result_hits = all_hits[:limit]
        self._parsed_hits_count = len(result_hits)

        if result_hits:
            self._last_search_success = True
            self._last_search_error = ""
        else:
            self._last_search_success = False
            self._last_search_error = f"0 hits for '{query[:80]}' after {raw_count} raw results"

        return result_hits

    def _try_search(self, query: str, user_id: str, limit: int) -> tuple[list[dict], int]:
        try:
            results = self._client.search(query, user_id=user_id, limit=limit)
            if isinstance(results, list):
                hits = [{"memory": r.get("memory", ""), "metadata": r.get("metadata", {})} for r in results]
                return hits, len(results)
            if isinstance(results, dict) and "results" in results:
                items = results["results"]
                if isinstance(items, list):
                    hits = [{"memory": r.get("memory", ""), "metadata": r.get("metadata", {})} for r in items]
                    return hits, len(items)
            return [], 0
        except Exception:
            return [], 0

    # ── build_memory_context ──────────────────────────────────────────────────

    def build_memory_context(self, user_id: str, session_id: str, query: str) -> dict:
        ctx = _empty_context()
        ctx["provider_mode"] = self._provider_mode

        if not self.is_available():
            ctx["last_search_error"] = "Mem0 unavailable"
            return ctx

        hits = self.search(user_id, session_id, query, limit=8)
        ctx["raw_hits_count"] = self._raw_hits_count
        ctx["parsed_hits_count"] = self._parsed_hits_count
        ctx["last_add_success"] = self._last_add_success
        ctx["last_add_error"] = self._last_add_error
        ctx["last_search_success"] = self._last_search_success
        ctx["last_search_error"] = self._last_search_error

        if not hits:
            return ctx

        ctx["memory_available"] = True
        ctx["memory_hits_count"] = len(hits)
        ctx["raw_hits_compact"] = [
            {"memory": h["memory"][:200], "event_type": h.get("metadata", {}).get("event_type", "")}
            for h in hits[:5]
        ]

        for h in hits:
            meta = h.get("metadata", {})
            evt = meta.get("event_type", "")
            mem_text = h.get("memory", "")

            if evt == "order_resolved" and meta.get("order_id") and not ctx["recent_order_id"]:
                ctx["recent_order_id"] = meta.get("order_id")
            if meta.get("flight_id") and not ctx["recent_flight_id"]:
                ctx["recent_flight_id"] = meta.get("flight_id")
            if meta.get("workflow") and not ctx["recent_workflow"]:
                ctx["recent_workflow"] = meta.get("workflow")

            if evt in ("seat_options_shown",) or "seat_options_shown" in mem_text:
                if not ctx["recent_seat_options_summary"]:
                    ctx["recent_seat_options_summary"] = mem_text[:200]
                if not ctx["recent_topic"]:
                    ctx["recent_topic"] = "seat"
            if meta.get("recommended_seat") and not ctx["recent_recommended_seat"]:
                ctx["recent_recommended_seat"] = meta.get("recommended_seat")
            if meta.get("seat_preferences") and not ctx["recent_seat_preferences"]:
                ctx["recent_seat_preferences"] = meta.get("seat_preferences")

            if evt in ("refund_calculated",) or "refund" in mem_text.lower():
                if not ctx["recent_refund_summary"]:
                    ctx["recent_refund_summary"] = mem_text[:200]
                if not ctx["recent_topic"]:
                    ctx["recent_topic"] = "refund"

            if evt == "policy_retrieved" and meta.get("policy_type"):
                pt = meta["policy_type"]
                if pt not in ctx["recent_policy_topics"]:
                    ctx["recent_policy_topics"].append(pt)

            if evt == "unsupported_capability" and not ctx["recent_unsupported_capability"]:
                ctx["recent_unsupported_capability"] = meta.get("capability", mem_text[:100])

            if evt in ("conversation_turn", "assistant_response") and not ctx["recent_topic"]:
                if any(kw in mem_text for kw in ["座位", "靠窗", "过道", "换座", "seat"]):
                    ctx["recent_topic"] = "seat"
                elif any(kw in mem_text for kw in ["退款", "退票", "取消", "refund"]):
                    ctx["recent_topic"] = "refund"
                elif any(kw in mem_text for kw in ["订单", "航班", "order", "flight"]):
                    ctx["recent_topic"] = "order_flight"

        parts = []
        if ctx["recent_order_id"]:
            parts.append(f"订单:{ctx['recent_order_id']}")
        if ctx["recent_workflow"]:
            parts.append(f"流程:{ctx['recent_workflow']}")
        if ctx["recent_topic"]:
            parts.append(f"话题:{ctx['recent_topic']}")
        if ctx["recent_recommended_seat"]:
            parts.append(f"推荐座:{ctx['recent_recommended_seat']}")
        if ctx["recent_seat_options_summary"]:
            parts.append(f"座位:{ctx['recent_seat_options_summary'][:80]}")
        if ctx["recent_refund_summary"]:
            parts.append(f"退款:{ctx['recent_refund_summary'][:80]}")
        ctx["memory_summary"] = "; ".join(parts) if parts else "无相关记忆"

        return ctx


# ═══════════════════════════════════════════════════════════════════════════════
# Search query helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _has_implicit_order_ref(msg: str) -> bool:
    return any(kw in msg for kw in ["我的票", "我的航班", "我那张票", "这张票", "刚才那个", "我的订单", "我那"])


def _is_seat_followup(msg: str) -> bool:
    return any(kw in msg for kw in ["推荐一个", "推荐个", "给我推荐", "那你推荐", "那推荐",
                                     "花钱吗", "收费吗", "多少钱", "费用",
                                     "换好一点的", "好一点的", "有没有靠窗", "有没有过道",
                                     "换到", "换个"])


def _is_upgrade_query(msg: str) -> bool:
    return any(kw in msg for kw in ["升舱", "升级舱位", "升级", "upgrade"])


def _is_refund_followup(msg: str) -> bool:
    return any(kw in msg for kw in ["能退", "退多少", "退款", "取消"])


def _hit_in_list(hit: dict, hits: list[dict]) -> bool:
    mem = hit.get("memory", "")
    for h in hits:
        if h.get("memory", "") == mem:
            return True
    return False


def _empty_context() -> dict:
    return {
        "memory_available": False, "memory_hits_count": 0,
        "recent_order_id": None, "recent_flight_id": None,
        "recent_workflow": None, "recent_topic": None,
        "recent_seat_preferences": None, "recent_seat_options_summary": None,
        "recent_recommended_seat": None, "recent_refund_summary": None,
        "recent_policy_topics": [], "recent_unsupported_capability": None,
        "memory_summary": "", "raw_hits_compact": [],
        "provider_mode": "unavailable",
        "last_add_success": None, "last_add_error": "",
        "last_search_success": None, "last_search_error": "",
        "raw_hits_count": 0, "parsed_hits_count": 0,
    }
