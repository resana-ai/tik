"""Invites, referee links, HR forms and notices past their time (every 15 minutes)."""

from tik_api.jobs import main
from tik_api.services import housekeeping


async def job(session, platform, settings):  # type: ignore[no-untyped-def]
    return await housekeeping.expire_links(session, platform, settings)


if __name__ == "__main__":
    main("expire_links", job)
