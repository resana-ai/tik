"""Shared fixtures: a real PostgreSQL 18 (Testcontainers), migrations, a non-superuser app role (so
Row-Level Security is actually enforced), the fake Platform and authenticated HTTP clients."""

import asyncio
import os
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated, Any

import pytest
from cryptography.hazmat.primitives import serialization
from fastapi import FastAPI, Header
from httpx import ASGITransport, AsyncClient

os.environ.setdefault("TIK_DATABASE_URL", "postgresql+asyncpg://unused:unused@localhost:1/x")
os.environ.setdefault("TIK_OIDC_ISSUER", "https://id.test/resana")
os.environ.setdefault("TIK_OIDC_JWKS_URL", "https://id.test/resana/jwks")
os.environ.setdefault("TIK_SECRET_KEY", "test-secret-key-test-secret-key-0000")
os.environ.setdefault("TIK_PLATFORM_MODE", "fake")
os.environ.setdefault("TIK_ENV", "test")
os.environ.setdefault("TIK_MCP_ALLOWED_HOSTS", '["test"]')  # the ASGI test client calls http://test
os.environ.setdefault("TIK_INTERNAL_TOKEN", "test-internal-token-test-internal-token")
os.environ.setdefault("TIK_ISSUER_HOST", "tik.test")
os.environ.setdefault("TIK_CREDENTIALS_BASE_URL", "http://tik.test/api")
os.environ.setdefault("TIK_PUBLIC_URL", "http://tik.test")
os.environ.setdefault("TIK_PORTAL_URL", "http://portal.tik.test")

from tik_api.platform.fake import FakePlatform
from tik_api.security import Principal, current_principal
from tik_api.settings import get_settings
from tik_common.vc import jose

POSTGRES_IMAGE = os.environ.get("TEST_POSTGRES_IMAGE", "postgres:18-alpine")
APP_ROLE, APP_PASSWORD = "tik_app", "tik_app"
os.environ.setdefault("TIK_ISSUER_KEY_PEM", jose.generate_private_pem())

ALL_SCOPES = frozenset(
    {
        "tik.packages:read",
        "tik.requests:read",
        "tik.requests:write",
        "tik.reports:read",
        "tik.consents:write",
        "tik.checks:write",
        "tik.credentials:read",
        "tik.credentials:write",
        "tik.shares:write",
        "tik.org:write",
    }
)
OPS_SCOPES = frozenset({"tik.ops:write"})
FROZEN_AT = datetime(2026, 11, 1, 6, 30, tzinfo=UTC)  # a Sunday morning in Tehran
INTERNAL = {"X-Internal-Token": os.environ["TIK_INTERNAL_TOKEN"]}


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


async def _create_app_role(owner_url: str) -> None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(owner_url)
    async with engine.begin() as conn:
        await conn.execute(text(f"CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{APP_PASSWORD}' NOSUPERUSER NOBYPASSRLS"))
        await conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}"))
        await conn.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}"))
        await conn.execute(text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}"))
        # The relay migration test rolls the disposable database back to 0003,
        # then recreates later tables. Keep the same DML access after each round.
        await conn.execute(
            text(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {APP_ROLE}"
            )
        )
    await engine.dispose()


@contextmanager
def _test_postgres() -> Iterator[str]:
    """Use an isolated loopback test cluster in OpenSandbox, or Testcontainers by default."""
    if url := os.getenv("TEST_DISPOSABLE_POSTGRES"):
        from sqlalchemy.engine import make_url

        db = make_url(url)
        if (
            db.drivername != "postgresql+asyncpg"
            or db.host != "127.0.0.1"
            or db.query
            or not (db.database or "").startswith("test_tik_")
        ):
            raise ValueError("Expected a disposable loopback test_tik_ database without connection overrides")
        yield url
        return

    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="session")
def database_urls() -> Iterator[tuple[str, str]]:
    """(owner url, app-role url). Owner runs migrations; the app role is subject to RLS."""

    from tik_api.migrate import config

    with _test_postgres() as owner_url:
        from alembic import command

        command.upgrade(config(owner_url), "head")
        asyncio.run(_create_app_role(owner_url))
        user_part, host_part = owner_url.split("@", 1)
        scheme = user_part.split("://", 1)[0]
        yield owner_url, f"{scheme}://{APP_ROLE}:{APP_PASSWORD}@{host_part}"


@pytest.fixture(autouse=True)
def frozen_clock() -> Iterator[datetime]:
    from tik_api import clock

    clock.freeze(FROZEN_AT)
    yield FROZEN_AT
    clock.reset()


@pytest.fixture
def platform() -> FakePlatform:
    return FakePlatform(
        personas={
            "usr_admin": {"org_test": {"owner", "admin"}},
            "usr_recruiter": {"org_test": {"recruiter"}},
            "usr_manager": {"org_test": {"hiring_manager"}},
            "usr_viewer": {"org_test": {"viewer"}},
            "usr_other": {"org_other": {"owner", "admin"}},
            "usr_ops": {},
            "usr_ops2": {},
            "usr_leila": {},
            "usr_nima": {},
            "usr_sara": {},
        },
        names={
            "usr_admin": "نگار احمدی",
            "usr_recruiter": "مریم ستاد",
            "usr_manager": "علی مدیر",
            "usr_viewer": "پریا بیننده",
            "usr_other": "سارا محمدی",
            "usr_ops": "تیم عملیات ۱",
            "usr_ops2": "تیم عملیات ۲",
            "usr_leila": "لیلا رضایی",
            "usr_nima": "نیما کریمی",
            "usr_sara": "سارا کاظمی",
        },
        orgs={"org_test": "شرکت آزمایشی", "org_other": "شرکت دیگر"},
        phones={"usr_leila": "+989121234567", "usr_nima": "+989351112233", "usr_sara": "+989370001122"},
    )


@pytest.fixture
async def app(
    database_urls: tuple[str, str], platform: FakePlatform, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[FastAPI]:
    monkeypatch.setenv("TIK_DATABASE_URL", database_urls[1])
    get_settings.cache_clear()
    from tik_api.main import create_app

    application = create_app(platform=platform)
    async with application.router.lifespan_context(application):
        yield application
    get_settings.cache_clear()


type AsUser = Callable[..., None]


@pytest.fixture
def as_user(app: FastAPI) -> AsUser:
    """Switch the authenticated caller. The org comes from the X-Resana-Org header, the step-up proof
    from X-Step-Up-Token, exactly as in production."""
    state: dict[str, Any] = {}

    async def principal(
        x_resana_org: Annotated[str | None, Header()] = None, x_step_up_token: Annotated[str | None, Header()] = None
    ) -> Principal:
        return Principal(
            sub=str(state["sub"]),
            scopes=frozenset(state["scopes"]),
            org_id=x_resana_org,
            token="test-token",
            agent=state.get("agent"),
            kind="agent" if state.get("agent") else str(state.get("kind", "user")),
            step_up=x_step_up_token,
            name=str(state["sub"]),
        )

    app.dependency_overrides[current_principal] = principal

    def switch(
        sub: str = "usr_admin", scopes: frozenset[str] = ALL_SCOPES, agent: str | None = None, kind: str = "user"
    ) -> None:
        state.update(sub=sub, scopes=scopes, agent=agent, kind=kind)

    switch()
    return switch


@pytest.fixture
async def client(app: FastAPI, as_user: AsUser) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Resana-Org": "org_test", "Accept-Language": "fa"},
    ) as http:
        yield http


_ = serialization
