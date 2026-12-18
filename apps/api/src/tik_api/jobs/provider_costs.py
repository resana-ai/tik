"""Daily provider cost report: calls and cost per provider and environment (spec §4 "cost report")."""

from datetime import timedelta

from tik_api import clock
from tik_api.jobs import main
from tik_api.services import providers


async def job(session, platform, settings):  # type: ignore[no-untyped-def]
    return await providers.cost_report(session, clock.now() - timedelta(days=1))


if __name__ == "__main__":
    main("provider_costs", job)
