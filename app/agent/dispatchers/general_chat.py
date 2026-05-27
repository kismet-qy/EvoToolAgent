"""General chat / smalltalk dispatcher — extracted from airline_runtime.py."""

from app.core.llm import chat_completion


async def dispatch_general_chat(runtime, message: str) -> dict:
    """V2.1: fast template path, then LLM for open-ended chat."""
    answer = runtime._fast_chat_reply(message)
    if answer is not None:
        return runtime._dispatch_result(
            answer=answer,
            workflow="unknown", intent_level="query_only",
            tools_executed=[], tools_blocked=[], scenario="general_chat",
            write_action_executed=False)

    system_prompt = (
        "你是 EvoToolAgent，一个航空客服助手。你可以简短回答非业务对话并说明你的能力范围。"
        "不要声称你执行过任何业务操作。不要编造订单、航班、退款、政策或座位信息。"
        "如果用户问业务问题，请让用户提供订单号或具体描述需求。"
    )
    try:
        response = await chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": message},
            ],
            temperature=0.5, max_tokens=300,
        )
        answer = (response or "").strip()
    except Exception:
        answer = ""

    if not answer:
        answer = "我在。我是航空客服助手，可以帮你查询订单、航班、座位、退票等业务。有什么可以帮你的？"

    return runtime._dispatch_result(
        answer=str(answer),
        workflow="unknown", intent_level="query_only",
        tools_executed=[], tools_blocked=[], scenario="general_chat",
        write_action_executed=False)
