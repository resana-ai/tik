"""Stamp the publication of the status lists after a change (every 5 minutes)."""

from tik_api.jobs import main
from tik_api.services import housekeeping


async def job(session, platform, settings):  # type: ignore[no-untyped-def]
    return await housekeeping.publish_status_lists(session)


if __name__ == "__main__":
    main("status_lists", job)
