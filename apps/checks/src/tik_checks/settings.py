from functools import lru_cache
from typing import Any, Self
from urllib.parse import urlsplit

from pydantic import AnyHttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every setting is an env var with the ``TIK_CHECKS_`` prefix (``docs/configuration.md``)."""

    model_config = SettingsConfigDict(
        env_prefix="TIK_CHECKS_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: str = "dev"
    api_url: AnyHttpUrl = AnyHttpUrl("http://tik-api:8000")  # the API's internal routes (/internal/v1)
    internal_token: SecretStr = SecretStr("")  # shared secret of /internal/v1 (mTLS inside the cluster)
    worker_id: str = "checks-1"
    # Core Platform API: document parsing and the AI prompts
    platform_api_url: AnyHttpUrl = AnyHttpUrl("https://api.resana.ai/platform/v1")
    platform_token_url: AnyHttpUrl | None = None
    platform_client_id: str = "tik"
    platform_client_secret: SecretStr = SecretStr("")
    platform_timeout_seconds: float = 10.0
    platform_ai_timeout_seconds: float = 25.0
    # Providers (spec §8): licensed services only. A JSON list; each entry is an adapter of a kind, e.g.
    # {"id": "acme-kyc", "type": "http_json", "kind": "identity_match", "base_url": "https://…", "api_key": "…"}.
    # The ``sandbox-*`` providers are built in and exist only where TIK_CHECKS_ALLOW_SANDBOX is true.
    providers: list[dict[str, Any]] = []
    allow_sandbox: bool = True
    poll_seconds: float = 2.0
    metrics_port: int = 8901
    log_level: str = "INFO"
    otel_endpoint: str | None = None
    fetch_timeout_seconds: float = 8.0  # public certificate pages
    fetch_max_bytes: int = 400_000

    @model_validator(mode="after")
    def licensed_only(self) -> Self:
        if self.env not in {"staging", "prod"}:
            return self
        if self.allow_sandbox:
            raise ValueError("Sandbox providers are forbidden in production")
        seen: set[str] = set()
        for provider in self.providers:
            name = str(provider.get("id") or "")
            target = urlsplit(str(provider.get("base_url") or ""))
            if (
                not name
                or name in seen
                or name.lower().startswith("sandbox")
                or target.scheme != "https"
                or not target.hostname
                or target.username is not None
                or provider.get("type", "http_json") != "http_json"
                or provider.get("kind")
                not in {"identity_match", "identity_inquiry", "degree_registry", "certificate_verifier"}
                or not str(provider.get("api_key") or "").strip()
            ):
                raise ValueError("A licensed provider requires a unique ID, kind, HTTPS URL and key")
            seen.add(name)
        return self

    @property
    def token(self) -> str:
        return self.internal_token.get_secret_value()


@lru_cache
def get_settings() -> Settings:
    return Settings()
