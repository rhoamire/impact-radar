from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://impact_radar:impact_radar@localhost:15432/impact_radar"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "gemma4"
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost"]

    db_pool_min: int = 1
    db_pool_max: int = 10


@lru_cache
def get_settings() -> Settings:
    return Settings()
