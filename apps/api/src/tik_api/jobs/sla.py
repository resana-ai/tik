"""Alert on late requests, disputes and notices (every 15 minutes)."""

from tik_api.jobs import main
from tik_api.services import housekeeping


async def job(session, platform, settings):  # type: ignore[no-untyped-def]
    return await housekeeping.sla_check(session, platform, settings)


if __name__ == "__main__":
    main("sla", job)
