"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
_WEAK_JWT_SECRETS = {
    "",
    "replace-with-a-long-random-secret-key-min-32-chars",
    "risklens-local-dev-secret-change-in-production-32bytes",
    "risklens-dev-secret-change-in-production-min-32",
    "changeme",
    "secret",
}
_ALLOWED_JWT_ALGORITHMS = {"HS256", "HS384", "HS512"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", Path(".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "RiskLens"
    app_env: str = "development"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    database_url: str = Field(
        default=f"sqlite:///{(REPO_ROOT / 'backend' / 'risklens_dev.db').as_posix()}"
    )

    jwt_secret_key: str = "risklens-local-dev-secret-change-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    seed_demo_data: bool = True
    seed_admin_email: str = "admin@risklens.io"
    seed_admin_password: str = "ChangeMeAdmin!123"
    seed_analyst_email: str = "analyst@risklens.io"
    seed_analyst_password: str = "ChangeMeAnalyst!123"

    ml_artifacts_dir: str = str(REPO_ROOT / "ml" / "artifacts")
    live_stream_interval_seconds: float = 2.0
    live_stream_default_fraud_rate: float = 0.14
    max_batch_upload_rows: int = 5000

    trust_proxy_headers: bool = False
    rate_limit_enabled: bool = True
    login_rate_limit_per_minute: int = 15
    refresh_rate_limit_per_minute: int = 30
    demo_mode_enabled: bool = True
    demo_rate_limit_per_minute: int = 20
    demo_max_batch_rows: int = 100

    @model_validator(mode="after")
    def validate_security_settings(self) -> Settings:
        if self.jwt_algorithm not in _ALLOWED_JWT_ALGORITHMS:
            raise ValueError(f"Unsupported JWT algorithm: {self.jwt_algorithm}")
        if self.app_env.lower() == "production":
            if self.jwt_secret_key in _WEAK_JWT_SECRETS or len(self.jwt_secret_key) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be a strong random secret (>= 32 chars) in production"
                )
            if self.seed_demo_data and (
                self.seed_admin_password == "ChangeMeAdmin!123"
                or self.seed_analyst_password == "ChangeMeAnalyst!123"
            ):
                raise ValueError(
                    "Default seeded demo passwords cannot be used when APP_ENV=production"
                )
        return self

    @field_validator("database_url")
    @classmethod
    def normalize_postgres_url(cls, value: str) -> str:
        # Render/Neon/Heroku sometimes emit postgres:// or postgresql://
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://") and "+psycopg" not in value:
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def artifacts_path(self) -> Path:
        p = Path(self.ml_artifacts_dir)
        if p.is_absolute():
            return p
        return (REPO_ROOT / "backend" / p).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
