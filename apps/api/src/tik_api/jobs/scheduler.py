"""The scheduler of an installation without Kubernetes (local stack, ``compose.external.yaml``): every
CronJob of the chart on its own interval in one process (``python -m tik_api.jobs.scheduler``).
Run one copy of it; in a cluster the CronJobs run instead, with ``concurrencyPolicy: Forbid``."""

import signal
import time
from collections.abc import Awaitable, Callable
from typing import Any

import anyio
import structlog

from tik_api.db import create_sessionmaker
from tik_api.jobs import pii_scan, provider_costs, run_in
from tik_api.main import build_platform
from tik_api.services import housekeeping
from tik_api.settings import get_settings
from tik_common.logs import configure_logging

log = structlog.get_logger()

type Fn = Callable[[Any, Any, Any], Awaitable[Any]]
SCHEDULE: dict[str, tuple[int, Fn]] = {  # name: (seconds, function)
    "expire_links": (900, lambda s, p, c: housekeeping.expire_links(s, p, c)),
    "reminders": (3600, lambda s, p, c: housekeeping.send_reminders(s, p, c)),
    "retention": (3600, lambda s, p, c: housekeeping.retention_sweep(s, p, c)),
    "metering": (3600, lambda s, p, c: housekeeping.retry_metering(s, p)),
    "consents": (300, lambda s, p, c: housekeeping.sync_grants(s, p)),
    "status_lists": (300, lambda s, p, c: housekeeping.publish_status_lists(s)),
    "credential_reminders": (86_400, lambda s, p, c: housekeeping.credential_reminders(s, p, c)),
    "resume_waiting": (300, lambda s, p, c: housekeeping.resume_waiting(s, p, c)),
    "sla": (900, lambda s, p, c: housekeeping.sla_check(s, p, c)),
    "pii_scan": (86_400, pii_scan.job),
    "provider_costs": (86_400, provider_costs.job),
}


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    platform = build_platform(settings)
    stop = anyio.Event()
    log.info("scheduler_started", jobs=list(SCHEDULE))
    last: dict[str, float] = {}
    async with anyio.create_task_group() as tg:

        async def watch() -> None:
            with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as signals:
                async for _ in signals:
                    stop.set()
                    return

        tg.start_soon(watch)
        while not stop.is_set():
            now = time.monotonic()
            for name, (interval, fn) in SCHEDULE.items():
                if now - last.get(name, -interval) < interval:
                    continue
                first = name not in last
                last[name] = now
                try:
                    result = await run_in(sessionmaker, platform, settings, fn)
                    if first or result:
                        log.info("job_done", job=name, result=result)
                except Exception:
                    log.exception("job_failed", job=name)
            with anyio.move_on_after(15):
                await stop.wait()
        tg.cancel_scope.cancel()
    await platform.aclose()
    await engine.dispose()


if __name__ == "__main__":
    anyio.run(main)
