"""Mem0 Memory Adapter — 轻量记忆层，用于对话连续性和语义引用召回。

Mem0 是 advisory memory only。DB/工具结果是 source of truth。
Mem0 绝不能授权 write actions（cancel_order / change_seat）。

依赖: pip install mem0ai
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
    _IMPORT_DIAG.append("import mem0: OK")
except ImportError as e:
    _IMPORT_DIAG.append(f"import mem0 失败: {e}（请 pip install mem0ai）")

if _MEM0_IMPORT_OK:
    try:
        _Memory = mem0.Memory
        _MemoryClient = mem0.MemoryClient
        _IMPORT_DIAG.append(f"Memory / MemoryClient 类获取成功 (mem0ai v{getattr(mem0, '__version__', '?')})")
    except AttributeError as e:
        _IMPORT_DIAG.append(f"类获取失败: {e}")


# ═══════════════════════════════════════════════════════════════════════════════
# Adapter
# ═══════════════════════════════════════════════════════════════════════════════

class Mem0MemoryAdapter:
    """Mem0 轻量封装。

    参数:
    - llm_api_key: LLM API key（DeepSeek 或 OpenAI 兼容）。如不传，退而检查环境变量。
    - llm_base_url: LLM base URL。如不传，退而检查环境变量。
    - mem0_api_key: 如设置了则使用 MemoryClient (hosted)，否则使用 Memory (OSS)。
    """

    def __init__(self, llm_api_key: str = "", llm_base_url: str = "", mem0_api_key: str = ""):
        self._available = False
        self._client: Any = None
        self._init_error: str = ""

        if not _MEM0_IMPORT_OK:
            self._init_error = _IMPORT_DIAG[-1]
            return

        # ── 确定 API key ──
        api_key = mem0_api_key or os.environ.get("MEM0_API_KEY", "")
        if not api_key:
            # 复用 LLM key 作为 OPENAI_API_KEY（Mem0 OSS 需要它）
            api_key = llm_api_key or os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
            base_url = llm_base_url or os.environ.get("LLM_BASE_URL") or os.environ.get("OPENAI_BASE_URL", "")

            # 注入到环境变量，供 openai 客户端使用
            if api_key and not os.environ.get("OPENAI_API_KEY"):
                os.environ["OPENAI_API_KEY"] = api_key
            if base_url and not os.environ.get("OPENAI_BASE_URL"):
                os.environ["OPENAI_BASE_URL"] = base_url

        # ── 初始化客户端 ──
        try:
            if mem0_api_key or os.environ.get("MEM0_API_KEY"):
                if _MemoryClient is None:
                    raise RuntimeError("MemoryClient 类不可用")
                self._client = _MemoryClient(api_key=api_key or os.environ.get("MEM0_API_KEY", ""))
                self._available = True
            else:
                if _Memory is None:
                    raise RuntimeError("Memory 类不可用")
                self._client = _Memory()
                self._available = True
        except Exception as e:
            self._available = False
            self._init_error = f"{type(e).__name__}: {e}"

    def is_available(self) -> bool:
        return self._available and self._client is not None

    def get_diagnostics(self) -> dict:
        return {
            "available": self._available,
            "import_ok": _MEM0_IMPORT_OK,
            "has_api_key": bool(os.environ.get("OPENAI_API_KEY") or os.environ.get("MEM0_API_KEY")),
            "has_base_url": bool(os.environ.get("OPENAI_BASE_URL") or os.environ.get("LLM_BASE_URL")),
            "import_diag": _IMPORT_DIAG,
            "init_error": self._init_error,
        }

    # ── Memory API ────────────────────────────────────────────────────────────

    def add_turn(self, user_id: str, session_id: str, user_message: str,
                 assistant_message: str, metadata: dict | None = None) -> None:
        if not self.is_available():
            return
        try:
            meta = metadata or {}
            meta["session_id"] = session_id
            meta["event_type"] = "conversation_turn"
            self._client.add(user_message, user_id=user_id, metadata=meta)
            self._client.add(
                f"[assistant] {assistant_message[:300]}", user_id=user_id,
                metadata={"session_id": session_id, "event_type": "assistant_response", **meta},
            )
        except Exception:
            pass

    def add_event(self, user_id: str, session_id: str, event: dict) -> None:
        if not self.is_available():
            return
        try:
            summary = event.get("summary", json.dumps(event, ensure_ascii=False))
            meta = {"session_id": session_id, "event_type": event.get("event_type", "generic")}
            for k in ("order_id", "flight_id", "workflow", "route", "action_type",
                      "recommended_seat", "seat_preferences"):
                if k in event and event[k] is not None:
                    meta[k] = event[k]
            self._client.add(summary, user_id=user_id, metadata=meta)
        except Exception:
            pass

    def search(self, user_id: str, session_id: str, query: str, limit: int = 5) -> list[dict]:
        if not self.is_available():
            return []
        try:
            results = self._client.search(query, user_id=user_id, limit=limit)
            if isinstance(results, list):
                return [{"memory": r.get("memory", ""), "metadata": r.get("metadata", {})} for r in results[:limit]]
            if isinstance(results, dict) and "results" in results:
                items = results["results"]
                if isinstance(items, list):
                    return [{"memory": r.get("memory", ""), "metadata": r.get("metadata", {})} for r in items[:limit]]
            return []
        except Exception:
            return []

    def build_memory_context(self, user_id: str, session_id: str, query: str) -> dict:
        if not self.is_available():
            return _empty_context()

        hits = self.search(user_id, session_id, query, limit=8)
        if not hits:
            return _empty_context()

        ctx = _empty_context()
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


def _empty_context() -> dict:
    return {
        "memory_available": False, "memory_hits_count": 0,
        "recent_order_id": None, "recent_flight_id": None,
        "recent_workflow": None, "recent_topic": None,
        "recent_seat_preferences": None, "recent_seat_options_summary": None,
        "recent_recommended_seat": None, "recent_refund_summary": None,
        "recent_policy_topics": [], "recent_unsupported_capability": None,
        "memory_summary": "", "raw_hits_compact": [],
    }
