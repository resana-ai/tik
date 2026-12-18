"""Resume checks waiting for a provider; offer the fallback after 72 hours (every 5 minutes)."""

from tik_api.jobs import main
from tik_api.services import housekeeping


async def job(session, platform, settings):  # type: ignore[no-untyped-def]
    return await housekeeping.resume_waiting(session, platform, settings)


if __name__ == "__main__":
    main("resume_waiting", job)
