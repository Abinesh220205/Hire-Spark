from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Hire Spark API"
    # SQLite file by default so `alembic upgrade head` works with no database server.
    # For PostgreSQL set DATABASE_URL (docker-compose does this), e.g. postgresql+psycopg2://user:pass@localhost:5432/hirespark
    database_url: str = "sqlite:///./hirespark.db"

    secret_key: str = "change-me-in-production-use-a-long-random-string"
    algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 7

    upload_dir: Path = BASE_DIR / "uploads"
    max_resume_mb: int = 5
    allowed_resume_ext: tuple[str, ...] = (".pdf", ".docx")

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Assessment rules
    aptitude_questions: int = 30
    aptitude_minutes: int = 30
    aptitude_pass_correct: int = 15
    technical_questions: int = 6
    technical_pass_marks: int = 30  # out of 60
    max_proctor_violations: int = 3

    # Storage: "local" (dev) or "s3" (production; needs boto3 + S3_BUCKET)
    storage_backend: str = "local"
    s3_bucket: str | None = None
    s3_region: str | None = None
    s3_endpoint_url: str | None = None
    max_image_mb: int = 3
    public_base_url: str = "http://localhost:8000"

    # Email: without SMTP_HOST, emails are written to the log (dev outbox)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    email_from: str = "Hire Spark <no-reply@hirespark.dev>"
    scheduler_enabled: bool = True
    assessment_due_days: int = 7

    # Optional LLM key. Without it the app uses deterministic local fallbacks.
    anthropic_api_key: str | None = None
    google_client_id: str | None = None  # enables "Continue with Google" (OAuth 2.0 Web client ID)

    # Payments. Without Razorpay keys the app runs a clearly-labelled TEST gateway (no real money moves).
    razorpay_key_id: str | None = None
    razorpay_key_secret: str | None = None
    razorpay_webhook_secret: str | None = None
    invoice_company_name: str = "Hire Spark"
    invoice_gstin: str | None = None
    invoice_address: str | None = None
    free_job_limit: int = 3  # active jobs a company can have without a hiring plan


@lru_cache
def get_settings() -> Settings:
    return Settings()
