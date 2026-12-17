import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from tik_api import __version__, prompts
from tik_api.api.v1 import router as v1
from tik_api.api.v1.verify import wellknown
from tik_api.core_registration import register_until_done
from tik_api.db import create_sessionmaker
from tik_api.errors import install_problem_handlers, problem_only_openapi
from tik_api.health import router as health
from tik_api.idempotency import MemoryStore, RedisStore
from tik_api.mcp import ToolDeps, build_mcp
from tik_api.observability import setup_telemetry
from tik_api.platform import Platform
from tik_api.ratelimit import Limiter, PgLimiter, RedisLimiter, WithoutRateLimits
from tik_api.settings import Settings, get_settings
from tik_api.textguard import TextGuard

log = structlog.get_logger()


def build_platform(settings: Settings) -> Platform:
    if settings.platform_mode == "fake":
        from tik_api.platform.fake import FakePlatform

        return FakePlatform()
    from tik_api.platform.http import HttpPlatform

    return HttpPlatform(settings)


def create_app(platform: Platform | None = None) -> FastAPI:
    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(
        str(settings.database_url),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    platform = platform or build_platform(settings)
    tool_deps = ToolDeps(sessionmaker=sessionmaker, platform=platform)
    mcp_server, mcp_app = build_mcp(settings, tool_deps)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        from tik_api.services.bootstrap import bootstrap

        await bootstrap(sessionmaker, settings)
        redis = Redis.from_url(str(settings.redis_url)) if settings.redis_url else None
        app.state.idempotency = RedisStore(redis) if redis else MemoryStore()
        limiter: Limiter = RedisLimiter(redis) if redis else PgLimiter(sessionmaker)
        app.state.limiter = limiter if settings.rate_limits else WithoutRateLimits(limiter)
        registration = (
            asyncio.create_task(register_until_done(settings))
            if settings.platform_mode == "http" and settings.platform_token_url
            else None
        )
        if settings.platform_mode == "fake":  # a standalone run knows its prompts without a Core to tell
            for prompt_id, spec in prompts.load(settings.prompts_dir).items():
                await platform.register_prompt(prompt_id, spec)
        async with mcp_server.session_manager.run():
            try:
                yield
            finally:
                if registration is not None:
                    registration.cancel()
                    await asyncio.gather(registration, return_exceptions=True)
                app.state.shutting_down = True
                if redis is not None:
                    await redis.aclose()
                await platform.aclose()
                await engine.dispose()

    app = FastAPI(
        title="tik API",
        version=__version__,
        description="Tik: identity, education and employment verification, reference checks and a wallet of verified credentials. Part of Resana AI. Conventions: README §7 of the Resana docs.",
        lifespan=lifespan,
        root_path=settings.root_path,
        openapi_tags=[{"name": "me", "description": "The calling person and their permissions"}],
        generate_unique_id_function=lambda route: route.name,  # operationId = function name
    )
    app.state.sessionmaker = sessionmaker
    tool_deps.app = app
    app.state.platform = platform
    app.state.settings = settings
    install_problem_handlers(app)
    problem_only_openapi(app)
    app.add_middleware(TextGuard)  # inside CORS, so its 422 carries the CORS headers too
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "ETag",
            "Location",
            "RateLimit-Limit",
            "RateLimit-Remaining",
            "RateLimit-Reset",
            "Idempotent-Replayed",
        ],
    )
    app.include_router(health)
    app.include_router(wellknown)  # /.well-known/did.json at the root, as did:web requires
    from tik_api.mcp import protected_resource_router

    app.include_router(protected_resource_router(settings))  # RFC 9728: who issues tokens for /mcp
    app.include_router(v1, prefix="/v1")
    from tik_api.api.v1.internal import router as internal

    app.include_router(internal)
    app.mount("/mcp", mcp_app)  # MCP server (Streamable HTTP) for the Core MCP gateway
    setup_telemetry(app, service_name="tik-api", endpoint=settings.otel_endpoint, log_level=settings.log_level)
    return app


def __getattr__(name: str) -> FastAPI:
    # `uvicorn tik_api.main:app` builds the app lazily, so importing this module needs no env.
    if name == "app":
        return create_app()
    raise AttributeError(name)
