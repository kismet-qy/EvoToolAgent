"""应用配置，从 .env 文件和环境变量中加载。"""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    LLM_BASE_URL: str = "https://api.deepseek.com/v1"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "deepseek-chat"
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/evotoolagent.db"
    MAX_AGENT_STEPS: int = 5

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
