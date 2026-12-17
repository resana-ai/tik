from functools import lru_cache
from typing import Literal, Self

from pydantic import AnyHttpUrl, NonNegativeInt, PositiveInt, PostgresDsn, RedisDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from tik_api.prompts import missing


class Settings(BaseSettings):
    """Every setting is an env var with the ``TIK_`` prefix.

    ``docs/configuration.md`` is generated from this class (``scripts/config_table.py``); CI fails
    when it is stale.
    """

    model_config = SettingsConfigDict(env_prefix="TIK_", env_file=".env", extra="ignore", hide_input_in_errors=True)

    env: Literal["dev", "test", "staging", "prod"] = "dev"  # stricter checks in staging and prod
    root_path: str = ""  # "/api" when an HTTPRoute rewrites /api → /
    port: int = 8000  # the port Uvicorn listens on
    public_url: AnyHttpUrl = AnyHttpUrl("https://tik.resana.ai")  # tik-web: panel, wallet, verify page
    portal_url: AnyHttpUrl = AnyHttpUrl("https://portal.tik.resana.ai")  # tik-portal: links in messages
    # where verifiers fetch a credential's status list and issuer document (through tik-web's /api)
    credentials_base_url: AnyHttpUrl = AnyHttpUrl("https://tik.resana.ai/api")
    issuer_host: str = "tik.resana.ai"  # the host of did:web:<host>; a port is part of it locally
    database_url: PostgresDsn  # postgresql+asyncpg://…
    # connections one web worker may hold: replicas x web_workers x (db_pool_size + db_max_overflow)
    # must stay below the database's max_connections
    db_pool_size: PositiveInt = 10  # connections kept open per web worker
    db_max_overflow: NonNegativeInt = 5  # extra connections in a rush
    web_workers: PositiveInt = 1  # API processes in one container
    redis_url: RedisDsn | None = None  # Valkey: idempotency keys, rate limits
    kafka_bootstrap: str | None = None  # None disables the outbox relay and consumers (local runs)
    oidc_issuer: AnyHttpUrl  # Resana identity ("Sign in with Resana")
    oidc_jwks_url: AnyHttpUrl  # signing keys of the identity provider
    oidc_audience: str = "tik"  # expected `aud` of access tokens and step-up tokens
    # "fake" = in-process stand-in for Resana Core in tests and standalone runs
    platform_mode: Literal["http", "fake"] = "http"
    platform_api_url: AnyHttpUrl = AnyHttpUrl("https://api.resana.ai/platform/v1")
    platform_token_url: AnyHttpUrl | None = None  # client-credentials token endpoint of identity
    platform_client_id: str = "tik"  # service account of this product in Core
    platform_client_secret: SecretStr = SecretStr("")  # from Vault
    platform_timeout_seconds: float = 5.0  # per call to Core
    platform_ai_timeout_seconds: float = 25.0  # a model call may take longer
    core_register: bool = False  # announce scopes, plans, tools and prompts to the shared Core
    gateway_base_url: AnyHttpUrl | None = None  # where Core's MCP gateway reaches this API
    secret_key: SecretStr  # HMAC keys of contacts and national codes, field encryption (Vault in prod)
    # The issuer's ES256 key (PEM, PKCS#8). Never committed: the dev key is generated into the
    # untracked env file; staging and prod read it from Vault through an ExternalSecret.
    issuer_key_pem: SecretStr = SecretStr("")
    issuer_kid: str = "2026-1"
    # shared secret of the checks worker on /internal/v1 (stands in for mTLS inside the cluster)
    internal_token: SecretStr = SecretStr("")
    # sandbox providers answer from test inputs and are labelled as such everywhere; never in prod
    allow_sandbox_providers: bool = True
    # A real provider registry must also have a current checks-worker heartbeat.
    verification_enabled: bool = False
    prompts_dir: str | None = None  # directory holding prompts/tik/*.json (defaults to the repo's)
    otel_endpoint: str | None = None  # OTLP/HTTP, e.g. http://otel-collector:4318
    log_level: str = "INFO"
    cors_origins: list[str] = []  # browsers call the API through the web BFFs, so usually empty
    mcp_allowed_hosts: list[str] = [
        "tik.resana.ai",
        "tik-api.tik.svc",
        "tik-api.tik.svc:8000",
        "localhost",
        "localhost:8900",
        "tik-api.localhost:8900",
        "tik-api:8000",
        "api:8000",
        "test",
    ]
    authz_cache_seconds: int = 60  # cache of Core authorisation answers
    rate_limits: bool = True  # refused in staging and prod when false
    dev_upload_base_url: str | None = None  # fake platform only: where uploads go
    # dev and test only: when Core has no SMS provider the mobile code goes to the account's e-mail, and the
    # check says so; refused in staging and prod, where it would weaken the proof of mobile ownership
    otp_email_fallback: bool = False
    # the ops console: Core user ids allowed to work the manual queues (two-person rule applies)
    ops_user_ids: list[str] = []
    ops_org_ids: list[str] = []  # an organisation whose admins also act as Tik staff (dev only)

    @model_validator(mode="after")
    def _production_guards(self) -> Self:
        if self.env in {"staging", "prod"}:
            for name, value in self:
                secret = value.get_secret_value() if isinstance(value, SecretStr) else ""
                if secret.startswith(("dev-only", "change-me")) or secret.endswith("-dev-secret"):
                    raise ValueError(f"{name} still has its development value")
            if not self.platform_client_secret.get_secret_value():
                raise ValueError("platform_client_secret is required in staging and prod")
            if absent := missing(self.prompts_dir):
                raise ValueError(f"TIK_PROMPTS_DIR has no file for the prompts {', '.join(absent)}")
            if self.platform_mode != "http":
                raise ValueError("platform_mode must be 'http' outside dev and test")
            if self.redis_url is None or self.kafka_bootstrap is None:
                raise ValueError("redis_url and kafka_bootstrap are required in staging and prod")
            if len(self.secret_key.get_secret_value()) < 32:
                raise ValueError("secret_key must be at least 32 characters")
            if not self.rate_limits:
                raise ValueError("rate_limits cannot be switched off in staging and prod")
            if not self.issuer_key_pem.get_secret_value():
                raise ValueError("issuer_key_pem is required in staging and prod")
            if len(self.internal_token.get_secret_value()) < 32:
                raise ValueError("internal_token must be at least 32 characters")
        if self.env in {"staging", "prod"} and self.otp_email_fallback:
            raise ValueError("otp_email_fallback cannot be enabled in staging and prod")
        if self.env == "prod" and self.allow_sandbox_providers:
            raise ValueError("sandbox providers cannot be enabled in prod")
        return self

    @property
    def secret_bytes(self) -> bytes:
        return self.secret_key.get_secret_value().encode()

    @property
    def issuer_did(self) -> str:
        from tik_common.vc.did import did_web

        return did_web(self.issuer_host)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
