"""Deletion of card images, national codes, documents, referee data and expired shares (hourly)."""

from tik_api.jobs import main
from tik_api.services import housekeeping


async def job(session, platform, settings):  # type: ignore[no-untyped-def]
    return await housekeeping.retention_sweep(session, platform, settings)


if __name__ == "__main__":
    main("retention", job)
