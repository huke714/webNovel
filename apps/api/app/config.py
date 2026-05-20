from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://webnovel:webnovel@localhost:5432/webnovel"
    database_url_sync: str = "postgresql://webnovel:webnovel@localhost:5432/webnovel"
    redis_url: str = "redis://localhost:6379/0"
    chroma_host: str = "localhost"
    chroma_port: int = 8001
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 10080
    cors_origins: str = "http://localhost:3000"
    model_config_path: str = "config/models.yaml"
    stream_fallback_enabled: bool = True

    def resolved_model_config_path(self) -> str:
        from pathlib import Path
        p = Path(self.model_config_path)
        if p.is_file():
            return str(p)
        root = Path(__file__).resolve().parents[3]
        candidate = root / self.model_config_path
        return str(candidate) if candidate.is_file() else self.model_config_path
    training_output_dir: str = "./data/training_output"
    feedback_train_threshold: int = 500

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
