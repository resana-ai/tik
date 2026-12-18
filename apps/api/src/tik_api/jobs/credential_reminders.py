"""Tell people 30 days before a credential expires (daily)."""

from tik_api.jobs import main
from tik_api.services import housekeeping


async def job(session, platform, settings):  # type: ignore[no-untyped-def]
    return await housekeeping.credential_reminders(session, platform, settings)


if __name__ == "__main__":
    main("credential_reminders", job)
