"""Retry usage reports for checks that started while Core was unreachable (hourly)."""

from tik_api.jobs import main
from tik_api.services import housekeeping


async def job(session, platform, settings):  # type: ignore[no-untyped-def]
    return await housekeeping.retry_metering(session, platform)


if __name__ == "__main__":
    main("metering", job)
