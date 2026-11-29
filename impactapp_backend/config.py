import os
import secrets
from decimal import Decimal


def _split_env(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _database_uri():
    uri = os.getenv("DATABASE_URL") or "sqlite:///impactapp.db"
    if uri.startswith("postgres://"):
        uri = uri.replace("postgres://", "postgresql+psycopg2://", 1)
    elif uri.startswith("postgresql://"):
        uri = uri.replace("postgresql://", "postgresql+psycopg2://", 1)
    return uri


class Config:
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_DATABASE_URI = _database_uri()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or secrets.token_urlsafe(32)
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", "uploads")
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    FINANCIAL_ASSIGNMENTS_ENABLED = os.getenv("FINANCIAL_ASSIGNMENTS_ENABLED", "0") == "1"
    FINANCIAL_ADMIN_USER_ID = os.getenv("FINANCIAL_ADMIN_USER_ID", "")
    TRANSFERENCIAS_ENABLED = os.getenv("TRANSFERENCIAS_ENABLED", "0") == "1"
    PRIVATE_STORAGE_ROOT = os.getenv("PRIVATE_STORAGE_ROOT", "")
    TRANSFER_RECEIPT_MAX_BYTES = _int_env(
        "TRANSFER_RECEIPT_MAX_BYTES", 8 * 1024 * 1024
    )
    TRANSFER_MIN_AMOUNT = Decimal(os.getenv("TRANSFER_MIN_AMOUNT", "1000"))
    BANK_ACCOUNT_ENCRYPTION_KEY = os.getenv("BANK_ACCOUNT_ENCRYPTION_KEY", "")
    BANK_ACCOUNT_ENCRYPTION_KEY_OLD = os.getenv(
        "BANK_ACCOUNT_ENCRYPTION_KEY_OLD", ""
    )
    BANK_ACCOUNT_HASH_KEY = os.getenv("BANK_ACCOUNT_HASH_KEY", "")

    RATE_LIMIT_LOGIN_ATTEMPTS = _int_env("RATE_LIMIT_LOGIN_ATTEMPTS", 10)
    RATE_LIMIT_LOGIN_IP_ATTEMPTS = _int_env("RATE_LIMIT_LOGIN_IP_ATTEMPTS", 50)
    RATE_LIMIT_LOGIN_WINDOW = _int_env("RATE_LIMIT_LOGIN_WINDOW", 900)
    RATE_LIMIT_REGISTER_ATTEMPTS = _int_env("RATE_LIMIT_REGISTER_ATTEMPTS", 5)
    RATE_LIMIT_REGISTER_WINDOW = _int_env("RATE_LIMIT_REGISTER_WINDOW", 3600)
    RATE_LIMIT_PASSWORD_RESET_ATTEMPTS = _int_env(
        "RATE_LIMIT_PASSWORD_RESET_ATTEMPTS", 5
    )
    RATE_LIMIT_PASSWORD_RESET_WINDOW = _int_env(
        "RATE_LIMIT_PASSWORD_RESET_WINDOW", 3600
    )
    APP_PUBLIC_URL = os.getenv("APP_PUBLIC_URL", "").rstrip("/")
    RATE_LIMIT_UPLOAD_ATTEMPTS = _int_env("RATE_LIMIT_UPLOAD_ATTEMPTS", 30)
    RATE_LIMIT_UPLOAD_WINDOW = _int_env("RATE_LIMIT_UPLOAD_WINDOW", 3600)
    RATE_LIMIT_WEBHOOK_ATTEMPTS = _int_env("RATE_LIMIT_WEBHOOK_ATTEMPTS", 600)
    RATE_LIMIT_WEBHOOK_WINDOW = _int_env("RATE_LIMIT_WEBHOOK_WINDOW", 60)

    ALLOWED_ORIGINS = _split_env(
        "ALLOWED_ORIGINS",
        "http://localhost,http://127.0.0.1,http://10.0.2.2:5000",
    )

    WOMPI_PUBLIC_KEY = os.getenv("WOMPI_PUBLIC_KEY", "")
    WOMPI_PRIVATE_KEY = os.getenv("WOMPI_PRIVATE_KEY", "")
    WOMPI_INTEGRITY_SECRET = os.getenv("WOMPI_INTEGRITY_SECRET", "")
    WOMPI_EVENTS_SECRET = os.getenv("WOMPI_EVENTS_SECRET", "")
    WOMPI_ENV = os.getenv("WOMPI_ENV", "sandbox")
    WOMPI_ALLOW_PRODUCTION = os.getenv("WOMPI_ALLOW_PRODUCTION", "0") == "1"
    WOMPI_CURRENCY = os.getenv("WOMPI_CURRENCY", "COP")
    WOMPI_CHECKOUT_URL = os.getenv("WOMPI_CHECKOUT_URL", "https://checkout.wompi.co/p/")
    WOMPI_API_URL = os.getenv("WOMPI_API_URL", "https://sandbox.wompi.co/v1")
    WOMPI_MIN_AMOUNT = Decimal(os.getenv("WOMPI_MIN_AMOUNT", "1000"))
    DONATION_REDIRECT_URL = os.getenv(
        "DONATION_REDIRECT_URL", "https://transaction-redirect.wompi.co/check"
    )

    MAIL_ENABLED = os.getenv("MAIL_ENABLED", "0") == "1"
    MAIL_PROVIDER = os.getenv("MAIL_PROVIDER", "smtp").strip().lower()
    MAIL_HOST = os.getenv("MAIL_HOST", "")
    MAIL_PORT = _int_env("MAIL_PORT", 587)
    MAIL_USE_TLS = os.getenv("MAIL_USE_TLS", "1") == "1"
    MAIL_USE_SSL = os.getenv("MAIL_USE_SSL", "0") == "1"
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "")
    MAIL_FROM = os.getenv("MAIL_FROM", "")
    MAIL_FROM_NAME = os.getenv("MAIL_FROM_NAME", "ImpactApp")
    MAIL_TIMEOUT = _int_env("MAIL_TIMEOUT", 10)
    MAIL_API_KEY = os.getenv("MAIL_API_KEY", "")
    MAIL_API_URL = os.getenv("MAIL_API_URL", "")
    MAIL_API_TIMEOUT = _int_env("MAIL_API_TIMEOUT", 10)
    MAIL_MAX_ATTEMPTS = _int_env("MAIL_MAX_ATTEMPTS", 3)
