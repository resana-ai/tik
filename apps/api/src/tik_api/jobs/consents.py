"""Create Core grants and retry revocations that Core missed (every 5 minutes)."""

from tik_api.jobs import main
from tik_api.services import housekeeping


async def job(session, platform, settings):  # type: ignore[no-untyped-def]
    return await housekeeping.sync_grants(session, platform)


if __name__ == "__main__":
    main("consents", job)
