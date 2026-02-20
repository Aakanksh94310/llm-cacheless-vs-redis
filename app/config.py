from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = os.path.join(BASE_DIR, ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_MODE: str = "redisless"
    APP_NAME: str = "llm-cacheless-vs-redis"
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/llmcache"
    REDIS_URL: str = "redis://localhost:6379/0"

    CONTEXT_LAST_N: int = 6
    PROMPT_VERSION: str = "v1"
    TOOL_VERSION: str = "v1"
    
    # LLM config
    MODEL_NAME: str = "llama3.2"
    EMBEDDING_MODEL: str = "mxbai-embed-large" # High performance local embedding
    LLM_BASE_URL: str = "http://localhost:11434/v1"
    OPENAI_API_KEY: str = "ollama"

    LLM_DELAY_MS: int = 0
    SINGLEFLIGHT_TEST_SLEEP_MS: int = 0


settings = Settings()
