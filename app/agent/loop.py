"""Agent 主循环 — 驱动 LLM 多轮工具调用直到给出最终回答。"""
import json
from dataclasses import dataclass, field
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.llm import chat_completion_with_usage, LLMResponse
from app.tools.base import TOOL_DESCRIPTIONS
from app.agent.trace import TraceManager
from app.agent.executor import execute_tool


@dataclass
class AgentRunResult:
    final_answer: str
    llm_call_count: int = 0
    total_prompt_tokens: int | None = None
    total_completion_tokens: int | None = None
    total_tokens: int | None = None
    total_llm_latency_ms: int = 0
    average_llm_latency_ms: float = 0.0

    # V1.6-baseline: tool tracking
    requested_tools: list[str] = field(default_factory=list)

    # V1.5 新增：SOP usage
    sop_used: bool = False
    sop_match_count: int = 0
    sop_ids: list[str] = field(default_factory=list)
    sop_scores: list[float] = field(default_factory=list)


def build_system_prompt(allowed_tool_names: list[str] | None = None) -> str:
    if allowed_tool_names is not None:
        tool_list = "\n".join(
            f"- {name}: {desc}" for name, desc in TOOL_DESCRIPTIONS.items()
            if name in allowed_tool_names
        )
    else:
        tool_list = "\n".join(f"- {name}: {desc}" for name, desc in TOOL_DESCRIPTIONS.items())
    return f"""你是一个航空公司客服助手。你可以使用以下工具来帮助用户：

{tool_list}

你必须严格按照以下 JSON 格式回复，不要包含任何其他文字：

调用工具：
{{"type": "tool_call", "tool_name": "<工具名>", "tool_args": {{...}}}}

最终回答：
{{"type": "final_answer", "final_answer": "<你的回答>"}}

注意：
- 每次只能调用一个工具。
- 取消订单前必须先调用 calculate_refund 计算退款。
- 取消订单必须设置 confirm: true。
- final_answer 用中文回复用户。"""


def _accumulate_usage(result: AgentRunResult, llm_resp: LLMResponse):
    """将单次 LLMResponse 的使用量累加到 AgentRunResult。"""
    result.llm_call_count += 1
    result.total_llm_latency_ms += llm_resp.latency_ms
    if llm_resp.prompt_tokens is not None:
        result.total_prompt_tokens = (result.total_prompt_tokens or 0) + llm_resp.prompt_tokens
    if llm_resp.completion_tokens is not None:
        result.total_completion_tokens = (result.total_completion_tokens or 0) + llm_resp.completion_tokens
    if llm_resp.total_tokens is not None:
        result.total_tokens = (result.total_tokens or 0) + llm_resp.total_tokens


def _finalize_usage(result: AgentRunResult, requested_tools: list[str] | None = None):
    """计算平均值。"""
    if requested_tools is not None:
        result.requested_tools = requested_tools
    if result.llm_call_count > 0:
        result.average_llm_latency_ms = result.total_llm_latency_ms / result.llm_call_count


def parse_llm_response(content: str) -> dict | None:
    """解析 LLM 返回的 JSON，尝试多种策略。"""
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass
    if "```json" in content:
        try:
            start = content.index("```json") + 7
            end = content.index("```", start)
            return json.loads(content[start:end].strip())
        except (ValueError, json.JSONDecodeError):
            pass
    try:
        start = content.index("{")
        end = content.rindex("}") + 1
        return json.loads(content[start:end])
    except (ValueError, json.JSONDecodeError):
        pass
    return None


async def run_agent_loop(
    db: AsyncSession, user_id: str, user_message: str, trace_manager: TraceManager,
    temperature: float | None = None,
    top_p: float | None = None,
    max_tokens: int | None = None,
    sop_context: str | None = None,
    sop_match_count: int = 0,
    sop_ids: list[str] | None = None,
    sop_scores: list[float] | None = None,
    allowed_tool_names: list[str] | None = None,
    intent_level: str = "execute",
) -> AgentRunResult:
    system_content = build_system_prompt(allowed_tool_names)
    if sop_context:
        system_content = system_content + "\n\n" + sop_context

    messages = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": f"当前用户 user_id 是 {user_id}。用户消息：{user_message}"},
    ]

    result = AgentRunResult(
        final_answer="",
        sop_used=sop_context is not None,
        sop_match_count=sop_match_count,
        sop_ids=sop_ids or [],
        sop_scores=sop_scores or [],
    )

    requested_tools: list[str] = []

    await trace_manager.save_trace()

    for step in range(settings.MAX_AGENT_STEPS):
        llm_resp = await chat_completion_with_usage(
            messages, temperature=temperature, top_p=top_p, max_tokens=max_tokens
        )
        _accumulate_usage(result, llm_resp)
        llm_output = llm_resp.content
        parsed = parse_llm_response(llm_output)

        # 第一次解析失败，重试一次
        if not parsed:
            messages.append({"role": "assistant", "content": llm_output})
            messages.append({"role": "user", "content": "你的回复不是合法 JSON，请严格按照格式重新输出。"})
            llm_resp = await chat_completion_with_usage(
                messages, temperature=temperature, top_p=top_p, max_tokens=max_tokens
            )
            _accumulate_usage(result, llm_resp)
            llm_output = llm_resp.content
            parsed = parse_llm_response(llm_output)

        if not parsed:
            error_msg = "助手内部错误：无法生成合法 JSON 回复。"
            await trace_manager.add_step(error_message=error_msg)
            await trace_manager.fail(error_msg)
            result.final_answer = error_msg
            _finalize_usage(result, requested_tools)
            return result

        if parsed.get("type") == "final_answer":
            final_answer = parsed.get("final_answer", "")
            await trace_manager.finish(final_answer, "success")
            result.final_answer = final_answer
            _finalize_usage(result, requested_tools)
            return result

        elif parsed.get("type") == "tool_call":
            tool_name = parsed.get("tool_name", "")
            tool_args = parsed.get("tool_args", {})
            requested_tools.append(tool_name)
            exec_result = await execute_tool(db, tool_name, tool_args, intent_level=intent_level)

            await trace_manager.add_step(
                tool_name=tool_name,
                tool_args=tool_args,
                tool_result=exec_result.tool_result.model_dump(),
                policy_passed=exec_result.policy_passed,
                policy_reason=exec_result.policy_reason,
            )

            messages.append({"role": "assistant", "content": llm_output})
            messages.append({
                "role": "user",
                "content": f"工具执行结果：{json.dumps(exec_result.tool_result.model_dump(), ensure_ascii=False)}",
            })
        else:
            error_msg = f"未知的 response type: {parsed.get('type')}"
            await trace_manager.add_step(error_message=error_msg)

    error_msg = "助手未能完成您的请求（达到最大执行步数），请稍后重试。"
    await trace_manager.fail(error_msg)
    result.final_answer = error_msg
    _finalize_usage(result, requested_tools)
    return result
