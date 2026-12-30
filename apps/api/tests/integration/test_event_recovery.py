"""Delivery failures and recovery against real event receipts and PostgreSQL."""

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select

from tests.integration.conftest import ok
from tests.integration.test_reminder_lifecycle import invite
from tik_api import clock
from tik_api.db import system_session
from tik_api.events.consumer import handle
from tik_api.events.handlers import HANDLERS
from tik_api.models.core import Check, Upload, VerificationRequest
from tik_api.models.people import CandidateInvite, EmploymentConfirmation, Referee
from tik_api.platform.fake import DEV_OTP_CODE
from tik_api.services import housekeeping
from tik_api.settings import get_settings
from tik_common.cloudevents import dumps, make_event

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
def deliver(app, platform):
    async def publish(topic: str, **payload: Any) -> None:
        event = dumps(make_event(type=topic, source="core", subject="tik", data=payload))
        for first in (True, False):
            assert await handle(app.state.sessionmaker, platform, HANDLERS, event) is first

    return publish


async def test_invitation_bounce_notifies_requester_only_once_and_close_stops_work(
    app, platform, make_request, deliver
):
    request = await make_request("pkg_01J9STD002")
    async with system_session(app.state.sessionmaker) as db:
        invite_row = await db.scalar(select(CandidateInvite).where(CandidateInvite.request_id == request["id"]))
        assert invite_row and invite_row.message_id
    message_id = invite_row.message_id
    await deliver("core.message.failed", message_id=message_id, product="tavan")
    await deliver("core.message.failed", message_id="unknown", product="tik")
    assert not any(n.kind == "tik.invite_bounced" for n in platform.notifications)
    for _ in range(2):
        await deliver("core.message.failed", message_id=message_id, product="tik")
    notices = [n for n in platform.notifications if n.kind == "tik.invite_bounced"]
    assert len(notices) == 1 and notices[0].recipient.user_id == "usr_recruiter" and notices[0].org_id == "org_test"
    assert notices[0].link.endswith(request["id"])
    async with system_session(app.state.sessionmaker) as db:
        invite_row = await db.get(CandidateInvite, invite_row.id)
        assert invite_row and invite_row.status == "bounced"
    await deliver("core.product.installed", org_id="org_test", product="tik")
    await deliver("core.product.uninstalled", org_id="org_test", product="tik")
    for org in ("personal", "other"):
        await deliver("core.org.closed", org_id=org)
    async with system_session(app.state.sessionmaker) as db:
        original = await db.get(VerificationRequest, request["id"])
        assert original and original.status == "awaiting_consent"
    await deliver("core.org.closed", org_id="org_test")
    async with system_session(app.state.sessionmaker) as db:
        original = await db.get(VerificationRequest, request["id"])
        assert original and original.status == "cancelled"


async def test_referee_delivery_failure_affects_only_one_invitation(
    app, client, platform, as_user, make_request, deliver
):
    check_id = await invite("referees", client, platform, make_request, as_user)
    async with system_session(app.state.sessionmaker) as db:
        rows = (await db.scalars(select(Referee).where(Referee.check_id == check_id))).all()
        assert len(rows) == 3 and rows[0].message_id
    await deliver("core.message.failed", message_id=rows[0].message_id, product="tik")
    notices = [n for n in platform.notifications if n.kind == "tik.referee_bounced"]
    assert len(notices) == 1 and notices[0].recipient.user_id == "usr_leila"
    async with system_session(app.state.sessionmaker) as db:
        bounced = await db.get(Referee, rows[0].id)
        assert bounced and bounced.status == "bounced" and bounced.token_hash is None
        other = await db.get(Referee, rows[1].id)
        assert other and other.status == "invited" and other.token_hash


async def test_hr_bounce_goes_back_to_manual_queue_instead_of_recontacting(
    app, client, platform, as_user, make_request, deliver
):
    check_id = await invite("hr", client, platform, make_request, as_user)
    async with system_session(app.state.sessionmaker) as db:
        confirmation = await db.scalar(
            select(EmploymentConfirmation).where(EmploymentConfirmation.check_id == check_id)
        )
        assert confirmation and confirmation.message_id
    before = len(platform.messages)
    await deliver("core.message.failed", message_id=confirmation.message_id, product="tik")
    as_user("usr_ops", scopes=frozenset({"tik.ops:write"}))
    tasks = await ok(await client.get("/v1/ops/tasks", params={"kind": "hr_contact_discovery"}))
    assert len(tasks["items"]) == 1 and tasks["items"][0]["context"]["reason"] == "bounced"
    decision = {"decision": {"outcome": "unable_to_verify"}, "reason": "No available company record or working contact"}
    verdict = await ok(await client.post(f"/v1/ops/tasks/{tasks['items'][0]['id']}/decisions", json=decision))
    assert verdict["status"] == "done" and len(platform.messages) == before
    async with system_session(app.state.sessionmaker) as db:
        check = await db.get(Check, check_id)
        assert check and check.result == "unable_to_verify" and check.reason_code == "company_closed"


async def test_reference_draft_then_decline_removes_contact_and_preserves_other_invites(
    app, client, platform, as_user, make_request
):
    await invite("referees", client, platform, make_request, as_user)
    addresses = [m["body"].split("/r/")[1].split()[0] for m in platform.messages if "/r/" in m["body"]]
    assert len(addresses) == 3
    url = f"/v1/reference-invites/{addresses[0]}"
    page = await ok(await client.get(url))
    challenge = await ok(await client.post(url + "/otp"), 201)
    verified = await ok(
        await client.post(url + "/otp/verify", json={"challenge_id": challenge["challenge_id"], "code": DEV_OTP_CODE})
    )
    answers = {"strength": "Delivered early"}
    assert (await client.put(url + "/draft", json={"answers": answers})).status_code == 401
    assert await ok(
        await client.put(
            url + "/draft", json={"answers": answers}, headers={"X-Step-Up-Token": verified["step_up_token"]}
        )
    ) == {"status": "saved"}
    assert (await ok(await client.get(url)))["draft"] == answers
    assert (await ok(await client.post(url + "/decline")))["status"] == "declined"
    assert (await client.get(url)).status_code == 410
    assert (await client.post(url + "/decline")).status_code == 410
    async with system_session(app.state.sessionmaker) as db:
        counts = await housekeeping.retention_sweep(db, platform, get_settings())
        ref = await db.get(Referee, page["reference_id"])
        assert ref and ref.draft_enc is None and ref.contact_enc is None and counts["contacts"] == 1
    assert (await client.get(f"/v1/reference-invites/{addresses[1]}")).status_code == 200
    clock.travel(timedelta(days=10))
    assert (await client.get(f"/v1/reference-invites/{addresses[1]}")).status_code == 410


async def test_scanning_removes_only_the_rejected_attachment(app, client, platform, as_user, deliver):
    as_user("usr_leila")
    files = []
    for _ in range(2):
        r = await ok(
            await client.post(
                "/v1/uploads",
                data={"kind": "document"},
                files={"file": ("evidence.pdf", b"%PDF-1.4 proof", "application/pdf")},
            ),
            201,
        )
        files.append(r["file_id"])
    first, other = files
    await deliver("core.file.scanned", file_id="not_registered", scan_status="clean")
    await deliver("core.file.scanned", file_id=first, scan_status="infected")
    await deliver("core.file.scanned", file_id=other, scan_status="clean")
    await deliver("core.document.parsed", file_id=other, status="parsed")
    async with system_session(app.state.sessionmaker) as db:
        failed = await db.get(Upload, first)
        good = await db.get(Upload, other)
        assert failed and failed.deleted_at and failed.scan == "infected"
        assert good and good.deleted_at is None and good.scan == "clean"
