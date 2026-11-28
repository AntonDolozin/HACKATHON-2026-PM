from functools import cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ANALYTICS_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    host: str = Field(default="127.0.0.1", min_length=1)
    port: int = Field(default=8001, ge=1, le=65535)
    max_body_bytes: int = Field(default=1_048_576, ge=1)
    max_import_rows: int = Field(default=1000, ge=1)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    mode: Literal["mock", "live"] = "mock"
    llm_provider: Literal["stub"] = Field(default="stub", validation_alias="LLM_PROVIDER")


@cache
def get_settings() -> Settings:
    return Settings()
