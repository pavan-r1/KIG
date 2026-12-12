from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[4]
load_dotenv(PROJECT_ROOT / ".env", override=False)


class Settings(BaseSettings):
    app_name: str = "Krishi Intelligence Grid"
    app_version: str = "0.1.0"
    app_env: str = "development"

    database_url: str = ""

    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = Field(
        default="",
        validation_alias=AliasChoices("SMTP_FROM_EMAIL", "SMTP_FROM"),
    )
    smtp_use_tls: bool = True
    login_otp_ttl_minutes: int = 5
    login_otp_max_attempts: int = 5
    sms_provider: Literal["console", "fast2sms"] = "console"
    fast2sms_api_key: str = ""
    fast2sms_route: str = "q"
    otp_expiry_minutes: int = 5

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
