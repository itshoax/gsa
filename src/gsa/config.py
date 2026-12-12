from datetime import date

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
  model_config = SettingsConfigDict(env_file=".env", extra="ignore")

  # fixed "today", so date rules (and evals) do not change with the calendar
  as_of: date = date(2026, 9, 1)

  timeout_rate: float = Field(1 / 12, ge=0, le=1)

  openai_api_key: SecretStr | None = None
  gemini_api_key: SecretStr | None = None
  primary_model: str = "gpt-5.4-mini"
  fallback_model: str = "gemini-2.5-flash"
  llm_timeout: float = 20
  prompt_version: str = "v1"

settings = Settings()
