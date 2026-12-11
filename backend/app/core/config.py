from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://reservehub:reservehub@localhost:5432/reservehub"
    db_pool_size: int = 20
    db_max_overflow: int = 30

    # Comma separated explicit origins. Never "*" (credentials/Authorization are used).
    cors_origins: str = "http://localhost:5173"

    # Auth: the API signs and verifies its own HS256 tokens.
    # At least 32 characters. Generate with the following command.
    # python -c "import secrets; print(secrets.token_urlsafe(48))"
    jwt_secret: str = ""
    jwt_audience: str = "authenticated"
    jwt_issuer: str = "reservehub"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    verify_token_hours: int = 24
    reset_token_minutes: int = 60
    login_max_failures: int = 5
    login_window_minutes: int = 15

    # Links in emails point here (the deployed frontend origin, no trailing slash needed).
    frontend_url: str = "http://localhost:5173"

    # Transactional email uses Brevo's HTTPS API and EMAIL_API_KEY.
    # SMTP_FROM supplies the verified sender identity.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True  # ignored on port 465 (implicit TLS)
    smtp_from: str = "ReserveHub <no-reply@example.com>"
    email_api_key: str = ""

    @field_validator("database_url")
    @classmethod
    def _use_psycopg_driver(cls, v: str) -> str:
        """Accept provider URLs (Supabase/Render give postgres:// or postgresql://) as-is."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix) :]
        return v

    max_page_size: int = 100
    max_request_bytes: int = 1_000_000

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip() and o.strip() != "*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
