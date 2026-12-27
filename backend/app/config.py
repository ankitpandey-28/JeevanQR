"""
QR Emergency Alert System - Configuration

Environment variables:
  PORT            - Server port (default: 3000)
  ALLOWED_ORIGIN  - CORS origin restriction (optional)
  SITE_URL        - Permanent site address used in QR codes (required on a public site outside Vercel)
  VERCEL_URL, VERCEL_BRANCH_URL - Temporary addresses (auto-set by Vercel, used in QR codes only on a preview)
  VERCEL_PROJECT_PRODUCTION_URL - Permanent address (auto-set by Vercel, used in QR codes if SITE_URL is not set)
  VERCEL_ENV      - production, preview or development (auto-set by Vercel)
  VERCEL          - Set by Vercel when running in serverless
  TOKEN_SECRET    - Signs QR tokens so they cannot be forged (recommended)
  ALLOW_UNSIGNED_TOKENS - Also accept QRs made before signing was enabled
  DATA_DIR        - Folder for database/ and uploads/ (default: project root)
  RATE_LIMIT_PER_MINUTE - Writes allowed per address, per action (0 turns it off)
  DATABASE_URL    - PostgreSQL address. JSON files are used if it is empty
  DATABASE_URL_UNPOOLED - Direct PostgreSQL address for schema changes (optional)
  CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET
                  - Needed only to delete photos from Cloudinary. Never in the frontend
  NODE_ENV        - Environment mode (development/production)
  HOME            - Home directory (absent in some serverless envs)
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables and .env file."""

    PORT: int = 3000
    ALLOWED_ORIGIN: str | None = None
    SITE_URL: str | None = None
    VERCEL_URL: str | None = None
    VERCEL_BRANCH_URL: str | None = None
    VERCEL_PROJECT_PRODUCTION_URL: str | None = None
    VERCEL_ENV: str | None = None
    VERCEL: str | None = None
    NODE_ENV: str = "development"
    HOME: str | None = None
    TOKEN_SECRET: str | None = None
    ALLOW_UNSIGNED_TOKENS: bool = False
    DATA_DIR: str | None = None
    RATE_LIMIT_PER_MINUTE: int = 20
    DATABASE_URL: str | None = None
    DATABASE_URL_UNPOOLED: str | None = None
    CLOUDINARY_CLOUD_NAME: str | None = None
    CLOUDINARY_API_KEY: str | None = None
    CLOUDINARY_API_SECRET: str | None = None

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def ENVIRONMENT(self) -> str:
        """Current environment name."""
        return self.NODE_ENV or "development"

    @property
    def is_serverless(self) -> bool:
        """Detect serverless environment (Vercel, or production with no HOME and no DATA_DIR)."""
        return (
            self.VERCEL is not None
            or (self.NODE_ENV == "production" and self.HOME is None and not self.DATA_DIR)
        )

    @property
    def uses_postgres(self) -> bool:
        """True if PostgreSQL holds the data, False for the JSON files."""
        return bool((self.DATABASE_URL or "").strip())

    @property
    def is_public_site(self) -> bool:
        """True on Vercel or in production, False in local development."""
        if self.VERCEL is not None:
            return self.VERCEL_ENV != "development"
        return self.NODE_ENV == "production"

    @property
    def is_preview(self) -> bool:
        """True on a Vercel preview, which is only for tests."""
        return self.VERCEL is not None and self.VERCEL_ENV == "preview"

    @property
    def BASE_DIR(self) -> Path:
        """Project root directory (parent of backend/)."""
        return Path(__file__).resolve().parent.parent.parent

    @property
    def FRONTEND_DIR(self) -> Path:
        """Frontend static files directory."""
        return self.BASE_DIR / "frontend"

    @property
    def DATABASE_DIR(self) -> Path:
        """JSON database files directory."""
        return Path(self.DATA_DIR or self.BASE_DIR) / "database"

    @property
    def UPLOADS_DIR(self) -> Path:
        """Uploaded files directory."""
        return Path(self.DATA_DIR or self.BASE_DIR) / "uploads"


settings = Settings()
