"""Configuration from environment variables."""
from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Load settings from .env file."""

    confluence_base_url: str = ""
    confluence_email: str = ""
    confluence_api_token: str = ""
    confluence_space_keys: str = ""
    max_pages: int = 8
    port: int = 8000
    max_upload_mb: int = 15
    max_files_per_session: int = 5
    session_ttl_minutes: int = 120
    offline_mode: bool = False

    class Config:
        env_file = Path(__file__).resolve().parent.parent / ".env"
        extra = "ignore"

    @property
    def base_url(self) -> str:
        return self.confluence_base_url

    @property
    def email(self) -> str:
        return self.confluence_email

    @property
    def token(self) -> str:
        return self.confluence_api_token


settings = Settings()
