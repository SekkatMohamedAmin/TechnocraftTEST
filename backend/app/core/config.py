"""Environment-driven backend settings (no hardcoded secrets)."""

from __future__ import annotations

import secrets
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[3]
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(32)


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "BEA Biometric KYC Backend"
    app_env: str = "development"
    database_url: str = "sqlite:///./bea_kyc.db"
    kyc_session_ttl_minutes: int = 30
    biometric_storage_dir: str = "./private_biometric_tmp"

    # Security & auth configuration (defaults safe for production; dev flags must be opted in)
    dev_auth_enabled: bool = False
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15

    # Controlled AI & fixture paths (fixtures disabled by default unless explicitly enabled)
    biometric_fixtures_enabled: bool = False
    fixtures_dir: Path = _REPO_ROOT / "data" / "synthetic"
    yunet_model_path: Path = _REPO_ROOT / "ai" / "models" / "face_detection_yunet_2023mar.onnx"
    sface_model_path: Path = _REPO_ROOT / "ai" / "models" / "face_recognition_sface_2021dec.onnx"
    max_fixture_bytes: int = 10 * 1024 * 1024  # 10 MB

    # Simulated banking & payment policy (prototype only)
    supported_currency: str = "DZD"
    default_simulated_wallet_balance: str = "10000.00"
    payment_verification_max_age_minutes: int = 10
    cors_allow_origins: list[str] = []

    model_config = SettingsConfigDict(
        env_prefix="BEA_",
        env_file=".env",
        extra="ignore",
    )

    def resolve_jwt_secret(self) -> str:
        """Return configured JWT secret, or ephemeral secret in dev-only mode."""
        if self.jwt_secret_key:
            return self.jwt_secret_key
        if self.app_env == "development" and self.dev_auth_enabled:
            return _EPHEMERAL_DEV_SECRET
        raise RuntimeError("BEA_JWT_SECRET_KEY must be configured outside development mode.")


settings = Settings()
