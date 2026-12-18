"""Reminders at 24/72 h (candidates, referees), 48/96 h (HR) and the university follow-up (hourly)."""

from tik_api.jobs import main
from tik_api.services import housekeeping


async def job(session, platform, settings):  # type: ignore[no-untyped-def]
    return await housekeeping.send_reminders(session, platform, settings)


if __name__ == "__main__":
    main("reminders", job)
