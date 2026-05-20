"""OpenAI-compatible LLM 客户端封装。"""
from openai import AsyncOpenAI
from app.core.config import settings

client = AsyncOpenAI(
    base_url=settings.LLM_BASE_URL,
    api_key=settings.LLM_API_KEY,
)


async def chat_completion(messages: list[dict]) -> str:
    """发送消息到 LLM 并返回响应文本。"""
    response = await client.chat.completions.create(
        model=settings.LLM_MODEL,
        messages=messages,
        temperature=0.1,
    )
    return response.choices[0].message.content
