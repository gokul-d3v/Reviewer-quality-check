import tempfile
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Brototype AI Interviewer Evaluator"
    database_url: str = "sqlite:///./dev.db"
    secret_key: str = "change-me-in-env"
    access_token_minutes: int = 480
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:3000"

    # Seed admin (used by `python -m app.seed`)
    admin_email: str = "admin@example.com"
    admin_password: str = "ChangeMe123!"

    # Uploads / temp processing. Videos are NEVER stored permanently.
    temp_dir: str = str(Path(tempfile.gettempdir()) / "brototype-eval")
    max_upload_mb: int = 4096
    allowed_extensions: str = "mp4,mov,webm,mkv,avi,m4v"
    allowed_link_hosts: str = "connect.brototype.com"
    link_download_timeout: int = 60

    # AI providers (adapters)
    stt_provider: str = "gemini"
    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    hf_token: str = ""
    hf_whisper_model: str = "openai/whisper-large-v3"
    groq_api_key: str = ""
    groq_whisper_model: str = "whisper-large-v3"
    cohere_api_key: str = ""
    cohere_transcribe_model: str = "cohere-transcribe-2.0-nano"
    chunk_minutes: int = 10

    # Processing
    run_jobs_inline: bool = False  # tests run synchronously
    max_concurrent_jobs: int = 2
    min_reviewer_sample: int = 5

    @property
    def extensions(self) -> set[str]:
        return {e.strip().lower() for e in self.allowed_extensions.split(",") if e.strip()}

    @property
    def link_hosts(self) -> set[str]:
        return {h.strip().lower() for h in self.allowed_link_hosts.split(",") if h.strip()}

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
