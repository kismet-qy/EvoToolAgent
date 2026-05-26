"""应用配置，从 .env 文件和环境变量中加载。"""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # LLM
    LLM_BASE_URL: str = "https://api.deepseek.com/v1"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "deepseek-chat"
    LLM_TEMPERATURE: float = 0.1
    LLM_TOP_P: float = 1.0
    LLM_MAX_TOKENS: int = 1024
    # Eval
    EVAL_TEMPERATURE: float = 0.05
    EVAL_TOP_P: float = 1.0
    EVAL_MAX_TOKENS: int = 1024
    STRICT_EVAL_TEMPERATURE: float = 0.0
    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/evotoolagent.db"
    AUTO_SEED_ON_STARTUP: bool = False
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_RECYCLE: int = 3600
    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    USE_REDIS_SESSION: bool = False
    SESSION_TTL_SECONDS: int = 86400
    # App
    APP_ENV: str = "local"
    MAX_AGENT_STEPS: int = 5
    # Router Shadow Mode
    ROUTER_SHADOW_ENABLED: bool = False
    ROUTER_SHADOW_TIMEOUT_MS: int = 1500
    # Gated RAG Integration V1
    RAG_GATED_INTEGRATION_ENABLED: bool = False
    # RAG Retriever
    RAG_RETRIEVER_BACKEND: str = "metadata_keyword"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
