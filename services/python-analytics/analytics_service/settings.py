from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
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
    llm_provider: Literal["stub", "groq"] = Field(default="stub", validation_alias="LLM_PROVIDER")
    ml_enabled: bool = False
    groq_api_key: SecretStr | None = Field(default=None, validation_alias="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-20b", validation_alias="GROQ_MODEL")
    # Local tabular datasets available to the dataset catalog. The container
    # ships them with the analytics package; deployments may point elsewhere.
    datasets_dir: Path | None = None


@cache
def get_settings() -> Settings:
    return Settings()
