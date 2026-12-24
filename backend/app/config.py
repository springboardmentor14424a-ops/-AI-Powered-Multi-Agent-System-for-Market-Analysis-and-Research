from pydantic_settings import BaseSettings
from functools import lru_cache
from typing import List


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+psycopg2://stockmind_user:stockmind_pass_2024@localhost:5432/stockmind_db"
    SECRET_KEY: str = "stockmind-super-secret-key-change-in-production-2024"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    GOOGLE_CLIENT_ID: str = ""
    GEMINI_API_KEY: str = ""
    FINNHUB_API_KEY: str = ""

    # Deployment, CORS & HTTPS Security settings
    ENVIRONMENT: str = "development"  # "development" | "production"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"
    ENABLE_HTTPS_REDIRECT: bool = False
    TRUSTED_HOSTS: str = "*"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    def get_cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    def get_trusted_hosts_list(self) -> List[str]:
        return [host.strip() for host in self.TRUSTED_HOSTS.split(",") if host.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
