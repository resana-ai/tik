"""Only a still-authorised work record or reference may be chased."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from tests.integration.conftest import invite_token, ok, step_up
from tests.integration.test_employer_flow import consent_all
from tik_api import clock
from tik_api.db import system_session
from tik_api.models.core import Check
from tik_api.models.people import Referee
from tik_api.platform.fake import FakePlatform
from tik_api.services import housekeeping
from tik_api.settings import get_settings

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def invite(
    which: str,
    client: AsyncClient,
    platform: FakePlatform,
    make_request: Callable[..., Any],
    as_user: Callable[..., Any],
) -> str:
    company = which == "hr"
    request = await make_request("pkg_01J9STD001" if company else "pkg_01J9STD004")
    ids = await consent_all(client, platform, as_user)
    if not company:
        await ok(
            await client.post(
                f"/v1/verification-requests/{request['id']}/references",
                json={
                    "referees": [
                        {"name": "First manager", "relationship": "manager", "contact": "manager@example.test"},
                        {"name": "Second coworker", "relationship": "peer", "contact": "coworker@example.test"},
                        {"name": "Former client", "relationship": "client", "contact": "client@example.test"},
                    ]
                },
            ),
            201,
        )
        return str(ids["by_type"]["reference"][0])
    job = ids["by_type"]["employment"][1]
    result = await ok(
        await client.post(
            f"/v1/checks/{job}/inputs",
            json={
                "employment": {
                    "employer": "North Wind",
                    "title": "Team lead",
                    "period_from": "1399-07",
                    "period_to": "1403-12",
                    "method": "employer_confirmation",
                    "hr_contact": "suggested@example.test",
                }
            },
        )
    )
    assert result["next"] == "manual_review"
    as_user("usr_ops", scopes=frozenset({"tik.ops:write"}))
    tasks = await ok(await client.get("/v1/ops/tasks", params={"kind": "hr_contact_discovery"}))
    await ok(
        await client.post(
            f"/v1/ops/tasks/{tasks['items'][0]['id']}/decisions",
            json={
                "decision": {"contact": "hr@northwind.example"},
                "reason": "independently confirmed the official contact",
            },
        )
    )
    as_user("usr_leila")
    return str(job)


async def remind(app: Any, platform: FakePlatform) -> dict[str, int]:
    async with system_session(app.state.sessionmaker) as session:
        return await housekeeping.send_reminders(session, platform, get_settings())


@pytest.mark.parametrize(("which", "hours"), [("candidates", 72), ("referees", 72), ("hr", 96)])
async def test_delayed_sweep_preserves_the_just_delivered_reminder(
    client: AsyncClient,
    platform: FakePlatform,
    app: Any,
    make_request: Callable[..., Any],
    as_user: Callable[..., Any],
    which: str,
    hours: int,
) -> None:
    clock.freeze(clock.now())
    if which == "candidates":
        await make_request()
        as_user("usr_leila")
    else:
        await invite(which, client, platform, make_request, as_user)
    before = len(platform.messages)
    clock.travel(timedelta(hours=hours))
    sent = (await remind(app, platform))[which]
    assert sent > 0
    assert len(platform.messages) == before + sent
    link = invite_token(platform) if which == "candidates" else None
    clock.travel(timedelta(minutes=15))
    assert (await remind(app, platform))[which] == 0
    assert len(platform.messages) == before + sent
    if link:
        await ok(await client.get(f"/v1/candidate-invites/{link}"))


@pytest.mark.parametrize("which", ["hr", "referees"])
async def test_no_delayed_contact_after_consent_revocation(
    client: AsyncClient,
    platform: FakePlatform,
    app: Any,
    make_request: Callable[..., Any],
    as_user: Callable[..., Any],
    which: str,
) -> None:
    check_id = await invite(which, client, platform, make_request, as_user)
    consent = (await ok(await client.get("/v1/consents")))["items"][0]["id"]
    proof = await step_up(client, {"purpose": "consent_revoke", "consent_id": consent})
    await ok(await client.delete(f"/v1/consents/{consent}", headers=proof))
    async with system_session(app.state.sessionmaker) as session:
        record = await session.get(Check, check_id)
        assert record and record.status == "cancelled"
    before = len(platform.messages)
    clock.travel(timedelta(hours=49))
    counts = await remind(app, platform)
    assert counts[which] == 0
    assert len(platform.messages) == before


@pytest.mark.parametrize(("which", "count", "hours"), [("hr", 1, 48), ("referees", 3, 24)])
async def test_two_reminders_then_silence_and_neutral_expiry(
    client: AsyncClient,
    platform: FakePlatform,
    app: Any,
    make_request: Callable[..., Any],
    as_user: Callable[..., Any],
    which: str,
    count: int,
    hours: int,
) -> None:
    check_id = await invite(which, client, platform, make_request, as_user)
    before = len(platform.messages)
    clock.travel(timedelta(hours=hours, minutes=-1))
    assert (await remind(app, platform))[which] == 0
    for elapsed in (timedelta(minutes=1), timedelta(hours=48)):
        clock.travel(elapsed)
        assert (await remind(app, platform))[which] == count
        assert (await remind(app, platform))[which] == 0
    assert len(platform.messages) == before + 2 * count
    clock.travel(timedelta(days=10))
    assert (await remind(app, platform))[which] == 0
    category = "confirmations" if which == "hr" else "referees"
    for expected in (count, 0):
        async with system_session(app.state.sessionmaker) as session:
            expiry = await housekeeping.expire_links(session, platform, get_settings())
            assert expiry[category] == expected
            sweep = await housekeeping.retention_sweep(session, platform, get_settings())
            record = await session.get(Check, check_id)
            assert record
            if which == "hr":
                assert record.status == "manual_review"
                assert record.params["hr_attempts"] == 1
            else:
                assert record.result == "unable_to_verify"
                assert sweep["contacts"] == expected
                refs = list((await session.scalars(select(Referee).where(Referee.check_id == check_id))).all())
                assert len(refs) == count
                assert all(r.contact_enc is None and r.token_hash is None for r in refs)


@pytest.mark.parametrize("which", ["hr", "referees"])
async def test_defer_when_another_worker_is_settling_the_same_check(
    client: AsyncClient,
    platform: FakePlatform,
    app: Any,
    make_request: Callable[..., Any],
    as_user: Callable[..., Any],
    which: str,
) -> None:
    check_id = await invite(which, client, platform, make_request, as_user)
    before = len(platform.messages)
    clock.travel(timedelta(hours=49))
    async with system_session(app.state.sessionmaker) as other:
        assert await other.get(Check, check_id, with_for_update=True)
        assert (await remind(app, platform))[which] == 0
    assert len(platform.messages) == before
    assert (await remind(app, platform))[which] == (1 if which == "hr" else 3)
    assert (await remind(app, platform))[which] == 0
