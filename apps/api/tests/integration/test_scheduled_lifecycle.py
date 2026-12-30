"""Durable job receipts and timed transitions on disposable tenant rows."""

from collections.abc import AsyncIterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any

import anyio
import pytest
from sqlalchemy import select

from tests.integration.conftest import ok
from tests.integration.test_employer_flow import consent_all
from tests.integration.test_lifecycle import finished_identity_request
from tik_api import clock, jobs
from tik_api.db import system_session
from tik_api.jobs import (
    consents,
    credential_reminders,
    expire_links,
    metering,
    reminders,
    resume_waiting,
    retention,
    scheduler,
    sla,
    status_lists,
)
from tik_api.models.core import Check, Claim, Upload, VerificationRequest
from tik_api.models.outcomes import Report
from tik_api.models.people import OpsTask
from tik_api.models.wallet import Credential
from tik_api.services import checks, housekeeping
from tik_api.settings import get_settings

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
def run(app, platform):
    async def invoke(mod):
        return await jobs.run_in(app.state.sessionmaker, platform, get_settings(), mod.job)

    return invoke


async def test_unanswered_degree_is_escalated_twice_then_closed_as_unknown(
    client, app, platform, make_request, as_user, run
):
    await make_request("pkg_01J9STD003")
    ids = await consent_all(client, platform, as_user)
    check_id = ids["by_type"]["degree"][0]
    async with system_session(app.state.sessionmaker) as db:
        check = await db.get(Check, check_id)
        assert check
        check.status = "manual_review"
        task = checks.new_ops_task("degree_inquiry", check=check, tenant_id=check.tenant_id)
        db.add(task)
    # At 12/22/31 days the 7/14/20 business-day milestones are reached
    # independently of the weekday on which the worker started.
    for days, expected in ((0, 0), (12, 1), (10, 1), (9, 1)):
        clock.travel(timedelta(days=days))
        assert (await run(reminders))["university"] == expected
        assert (await run(reminders))["university"] == 0
    async with system_session(app.state.sessionmaker) as db:
        closed = await db.get(OpsTask, task.id)
        assert closed and closed.status == "cancelled" and closed.reminded_days == [7, 14]
        check = await db.get(Check, check_id)
        assert check and check.result == "unable_to_verify" and check.reason_code == "university_no_reply"


async def test_credential_reminders_and_status_publications_are_once_only(
    client, app, platform, make_request, as_user, run
):
    _, ctx = await finished_identity_request(client, app, platform, make_request, as_user)
    card = await ok(await client.post(f"/v1/checks/{ctx['check']}/add-to-wallet"), 201)
    async with system_session(app.state.sessionmaker) as db:
        cred = await db.get(Credential, card["credential_id"])
        assert cred
        cred.expires_at = clock.now() + timedelta(days=31)
    assert await run(credential_reminders) == 0
    clock.travel(timedelta(days=1, hours=1))
    assert await run(credential_reminders) == 1
    assert await run(credential_reminders) == 0
    messages = [n for n in platform.notifications if n.kind == "tik.credential_expiring"]
    assert len(messages) == 1 and messages[0].recipient.user_id == "usr_leila"
    assert messages[0].link.endswith("/wallet/credentials/" + card["credential_id"])
    await run(status_lists)
    assert await run(status_lists) == 0
    assert (await client.delete("/v1/me/credentials/" + card["credential_id"])).status_code == 204
    assert await run(status_lists) == 1
    assert await run(status_lists) == 0


async def test_old_invite_alerts_then_expires_without_billing(app, platform, make_request, run):
    created = await make_request("pkg_01J9STD002")
    async with system_session(app.state.sessionmaker) as db:
        request = await db.get(VerificationRequest, created["id"])
        assert request
        request.due_at = clock.now() - timedelta(hours=1)
    assert (await run(sla))["requests"] == 1
    assert (await run(sla))["requests"] == 0
    late = [n for n in platform.notifications if n.kind == "tik.request_late"]
    assert len(late) == 1 and late[0].recipient.user_id == "usr_recruiter"
    clock.travel(timedelta(days=10))
    assert (await run(expire_links))["requests"] == 1
    assert (await run(expire_links))["requests"] == 0
    assert await run(metering) == 0 and not platform.usage
    assert await run(consents) == {"created": 0, "revoked": 0}
    clock.travel(timedelta(days=31))
    assert (await run(retention))["invites"] > 0
    assert (await run(retention))["invites"] == 0


async def test_metering_retries_only_started_org_checks_and_recovery_offers_fallback_once(
    client, app, platform, make_request, as_user, run
):
    await make_request("pkg_01J9STD002")
    ids = await consent_all(client, platform, as_user)
    async with system_session(app.state.sessionmaker) as db:
        check = await db.get(Check, ids["all"][0])
        assert check
        check.status = "awaiting_provider"
        check.started_at = clock.now()
        check.awaiting_since = clock.now()
    platform.core_down = True
    assert await run(metering) == 0
    platform.core_down = False
    assert await run(metering) == 1
    assert await run(metering) == 0 and len(platform.usage) == 1
    assert (await run(resume_waiting))["fallback_offered"] == 0
    clock.travel(timedelta(hours=73))
    assert (await run(resume_waiting))["fallback_offered"] == 1
    assert (await run(resume_waiting))["fallback_offered"] == 0
    notices = [n for n in platform.notifications if n.kind == "tik.provider_delay"]
    assert len(notices) == 1 and notices[0].recipient.user_id == "usr_leila"


async def test_retention_retries_file_cleanup_after_a_core_outage(client, app, platform, make_request, as_user, run):
    created, ctx = await finished_identity_request(client, app, platform, make_request, as_user)
    evidence = []
    for _ in range(2):
        stored = await ok(
            await client.post(
                "/v1/uploads",
                data={"kind": "document"},
                files={"file": ("reference.pdf", b"%PDF-1.4 evidence", "application/pdf")},
            ),
            201,
        )
        evidence.append(stored["file_id"])
    async with system_session(app.state.sessionmaker) as db:
        check = await db.get(Check, ctx["check"])
        assert check
        claim = await checks.put_claim(db, check, "issuer", claimed="West College", verified="West College")
        upload = await db.get(Upload, evidence[0])
        assert upload
        upload.check_id = check.id
        upload.delete_at = None
        report = await db.scalar(select(Report).where(Report.request_id == created["id"]))
        assert report
        report.delivered_at = clock.now()
        report.retention_until = clock.now() + timedelta(days=32)
        report.file_key = evidence[1]
    clock.travel(timedelta(days=31))
    await run(retention)
    async with system_session(app.state.sessionmaker) as db:
        record = await db.get(Claim, claim.id)
        assert record and record.claimed_value_enc is None and record.verified_value_enc
        doc = await db.get(Upload, upload.id)
        assert doc and doc.delete_at and not doc.deleted_at
    clock.travel(timedelta(days=2))
    platform.core_down = True
    result = await run(retention)
    assert result["reports"] == 0
    platform.core_down = False
    result = await run(retention)
    assert result["reports"] == 1 and result["files"] >= 1
    assert (await run(retention))["reports"] == 0
    async with system_session(app.state.sessionmaker) as db:
        assert await db.get(Report, report.id) is None
        doc = await db.get(Upload, upload.id)
        assert doc and doc.deleted_at


async def test_single_process_scheduler_finishes_a_cycle_on_shutdown(app, platform, monkeypatch):
    """A graceful stop is honoured after in-flight jobs have finished, without sending real signals."""
    completed = []

    @contextmanager
    def signal_receiver(*signals: Any):
        async def send() -> AsyncIterator[Any]:
            yield signals[0]

        yield send()

    async def closure(db: Any, core: Any, settings: Any) -> None:
        assert core is platform
        completed.append(await housekeeping.sla_check(db, core, settings))

    async def failed(db, core, settings):
        raise RuntimeError("Job interrupted")

    monkeypatch.setattr(scheduler, "SCHEDULE", {"interrupted": (60, failed), "sla": (60, closure)})
    monkeypatch.setattr(anyio, "open_signal_receiver", signal_receiver)
    monkeypatch.setattr(scheduler, "build_platform", lambda settings: platform)
    monkeypatch.setattr(scheduler, "configure_logging", lambda level: None)
    await scheduler.main()
    assert completed == [{"requests": 0, "disputes": 0, "notices": 0}]
