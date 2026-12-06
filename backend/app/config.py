"""Environment-driven configuration. No secret is ever sent to the browser."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _hosted_environment() -> bool:
    """True when running on Vercel or an explicitly hosted deployment."""
    return os.getenv("VERCEL") == "1" or os.getenv("VECTOR_STUDIO_HOSTED") == "1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Ai_Vector_Studio"
    api_prefix: str = "/api/v1"
    # Serverless filesystems are read-only except /tmp. Keep the desktop and
    # Docker defaults unchanged; hosted deployments get an ephemeral /tmp store.
    data_dir: Path = Field(
        default_factory=lambda: Path("/tmp/ai-vector-studio-data")
        if _hosted_environment()
        else Path("data")
    )
    database_path: Path = Field(
        default_factory=lambda: Path("/tmp/ai-vector-studio-data/vector-studio.db")
        if _hosted_environment()
        else Path("data/vector-studio.db")
    )

    max_upload_bytes: int = 32 * 1024 * 1024
    max_pixels: int = 100_000_000
    allowed_origins: list[str] = Field(
        default_factory=lambda: ["*"] if _hosted_environment() else ["http://localhost:5173"]
    )

    # API authentication. The desktop shell generates a per-launch token and
    # passes it as API_TOKEN; hosted deployments must set their own token.
    api_token: str | None = Field(default=None, repr=False)
    trust_test_client: bool = True
    # For the self-hosted compose stack, the backend is not published and nginx
    # is the only client. Set TRUST_PROXY=true there; hosted installs should
    # leave it false and require API_TOKEN.
    trust_proxy: bool = False
    max_json_body_bytes: int = 2 * 1024 * 1024
    max_concurrent_generations: int = 2

    # At-rest provider key encryption. A random per-install key is generated
    # and stored with 0600 permissions when no explicit key is configured.
    key_encryption_key: str | None = Field(default=None, repr=False)

    provider_timeout_seconds: float = 120.0
    provider_max_response_bytes: int = 32 * 1024 * 1024
    allow_local_providers: bool = False

    # Optional server-side provider bootstrap. The credential is read from the
    # environment and referenced by providers; it is never sent to the browser.
    xkiro_base_url: str | None = None
    xkiro_api_key: str | None = Field(default=None, repr=False)
    xkiro_model_ids: str = ""

    max_generation_takes: int = 6
    max_generation_seconds: int = 900
    preview_interval_ms: int = 150
    max_svg_bytes: int = 8 * 1024 * 1024
    max_svg_elements: int = 30_000
    max_svg_depth: int = 60
    max_path_commands: int = 30_000

    redact_secrets: bool = True

    def resolved(self, value: Path) -> Path:
        return value if value.is_absolute() else (Path.cwd() / value)

    @property
    def images_dir(self) -> Path:
        return self.resolved(self.data_dir) / "images"

    @property
    def db_path(self) -> Path:
        return self.resolved(self.database_path)

    @property
    def xkiro_models(self) -> list[str]:
        return [item.strip() for item in self.xkiro_model_ids.split(",") if item.strip()]


settings = Settings()


def is_hosted() -> bool:
    """Runtime check shared by routing and generation code."""
    return _hosted_environment()


def load_env_references() -> None:
    """Make .env-backed credentials visible to ``api_key_env`` providers.

    pydantic-settings reads the .env file into ``settings`` but does not export
    those values into ``os.environ``. Provider adapters resolve ``api_key_env``
    with ``os.getenv``, so bootstrap-seeded providers (for example xKiro) would
    otherwise be configured but unable to authenticate. Exporting the secret
    here keeps it server-side; it is never serialized or logged.
    """
    if settings.xkiro_api_key and not os.getenv("XKIRO_API_KEY"):
        os.environ["XKIRO_API_KEY"] = settings.xkiro_api_key


load_env_references()


def ensure_directories() -> None:
    settings.images_dir.mkdir(parents=True, exist_ok=True)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)


def mask_secret(value: str | None) -> str | None:
    if not value:
        return None
    if not settings.redact_secrets:
        return value
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:3]}…{value[-3:]}"
