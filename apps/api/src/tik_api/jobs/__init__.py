"""CronJob entrypoints: ``python -m tik_api.jobs.<name>`` (spec §4 "background and scheduled jobs").

Each job opens one cross-tenant transaction (``system_session``), runs one idempotent function from
:mod:`tik_api.services.housekeeping` and prints a JSON line of counts (no personal data).
"""

import json
import sys
from collections.abc import Awaitable, Callable
from typing import Any

import anyio

from tik_api.db import SessionMaker, create_sessionmaker, system_session
from tik_api.platform import Platform
from tik_api.settings import Settings, get_settings
from tik_common.logs import configure_logging

type JobFn = Callable[[Any, Platform, Settings], Awaitable[Any]]


async def run_job(name: str, fn: JobFn) -> Any:
    from tik_api.main import build_platform

    settings = get_settings()
    configure_logging(settings.log_level)
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    platform = build_platform(settings)
    try:
        result = await run_in(sessionmaker, platform, settings, fn)
    finally:
        await platform.aclose()
        await engine.dispose()
    sys.stdout.write(json.dumps({"job": name, "result": result}, default=str) + "\n")
    return result


async def run_in(sessionmaker: SessionMaker, platform: Platform, settings: Settings, fn: JobFn) -> Any:
    async with system_session(sessionmaker) as session:
        return await fn(session, platform, settings)


def main(name: str, fn: JobFn) -> None:
    anyio.run(run_job, name, fn)
