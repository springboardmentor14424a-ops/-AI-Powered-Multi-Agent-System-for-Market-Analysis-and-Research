from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8-sig",
        hide_input_in_errors=True,
        extra="ignore",
    )

    app_name: str = "Multi-Agent Stock Research Analyst"
    app_env: str = "development"
    database_url: SecretStr | None = None
    allowed_cors_origins: list[str] = Field(default_factory=list)
    jwt_secret: SecretStr | None = None
    access_token_minutes: int = Field(default=30, ge=1, le=1440)
    google_client_id: str | None = None
    apple_client_id: str | None = None
