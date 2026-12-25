from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


def normalize_async_database_url(url: str) -> str:
    """Normalize PostgreSQL URLs (incl. Neon/Supabase copy-paste URLs) to asyncpg format."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+asyncpg://" + cleaned[len("postgres://") :]
    elif cleaned.startswith("postgresql://"):
        cleaned = "postgresql+asyncpg://" + cleaned[len("postgresql://") :]

    parts = urlsplit(cleaned)
    if parts.scheme == "postgresql+asyncpg" and parts.query:
        params = parse_qsl(parts.query, keep_blank_values=True)
        normalized: list[tuple[str, str]] = []
        for key, value in params:
            if key == "sslmode":
                normalized.append(("ssl", value))
            elif key == "channel_binding":
                # asyncpg does not accept libpq's channel_binding query parameter.
                continue
            else:
                normalized.append((key, value))
        cleaned = urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(normalized), parts.fragment)
        )
    return cleaned


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://twiggy:twiggy@localhost:5432/twiggy_genie"
    database_url_direct: str | None = None
    database_url_pooled: str | None = None
    db_pool_mode: Literal["direct", "pooled"] = "direct"

    jwt_secret: str = "dev-only-change-me-jwt-secret"
    eval_token_ttl_days: int = 7
    genie_internal_auth_secret: str = "dev-only-change-me-internal-auth-secret"

    cors_origins: str = "http://localhost:3000"
    confirmation_ttl_seconds: int = 600
    high_value_threshold_inr: int = 2000
    simulator_step_seconds: int = 8
    enforce_open_hours: bool = False
    seed_demo_user: bool = True

    data_dir: str = str(REPO_ROOT / "data" / "twiggy_genie_v1")

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_db_url(cls, value: str) -> str:
        return normalize_async_database_url(str(value))

    @field_validator("database_url_direct", "database_url_pooled", mode="before")
    @classmethod
    def _normalize_optional_db_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        if not cleaned:
            return None
        return normalize_async_database_url(cleaned)

    @field_validator("db_pool_mode", mode="before")
    @classmethod
    def _normalize_pool_mode(cls, value: str) -> str:
        return str(value).strip().lower()

    def effective_database_url(self, pool_mode: str | None = None) -> str:
        """Select direct or pooled URL based on pool_mode, falling back to database_url."""
        mode = (pool_mode or self.db_pool_mode).strip().lower()
        if mode == "pooled":
            return self.database_url_pooled or self.database_url
        return self.database_url_direct or self.database_url

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_data_dir(self) -> Path:
        path = Path(self.data_dir)
        if not path.is_absolute():
            return (REPO_ROOT / path).resolve()
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
