from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
  model_config = SettingsConfigDict(env_file=".env", extra="ignore")

  timeout_rate: float = Field(1 / 12, ge=0, le=1)

settings = Settings()
