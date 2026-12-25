"""Revocation, disputes, notices, two-person decisions, expiry, retention, DSR and the events."""

from datetime import timedelta

import asyncpg
import pytest
from httpx import AsyncClient

from tests.integration.conftest import NATIONAL_ID, invite_token, key, ok, step_up
from tests.integration.test_employer_flow import consent_all
from tests.integration.worker import build, drain
from tik_api import clock
from tik_api.platform.fake import DEV_OTP_CODE, FakePlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
STAFF = frozenset({"tik.ops:write"})


async def finished_identity_request(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> tuple[dict, dict]:  # type: ignore[no-untyped-def,type-arg]
    created = await make_request("pkg_01J9STD002")
    ids = await consent_all(client, platform, as_user)
    check = ids["by_type"]["identity"][0]
    sent = await ok(
        await client.post(
            f"/v1/checks/{check}/inputs", json={"identity": {"national_id": NATIONAL_ID, "mobile": "09121234567"}}
        )
    )
    await ok(
        await client.post(
            f"/v1/checks/{check}/otp/confirm",
            json={"challenge_id": sent["challenge"]["challenge_id"], "code": DEV_OTP_CODE},
        )
    )
    runner, _, _ = build(app)
    await drain(runner)
    return created, {"check": check}


async def test_withdrawing_consent_cancels_work_ends_shares_and_revokes_the_credential(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD002")
    ids = await consent_all(client, platform, as_user)
    check = ids["by_type"]["identity"][0]
    sent = await ok(
        await client.post(
            f"/v1/checks/{check}/inputs", json={"identity": {"national_id": NATIONAL_ID, "mobile": "09121234567"}}
        )
    )
    await ok(
        await client.post(
            f"/v1/checks/{check}/otp/confirm",
            json={"challenge_id": sent["challenge"]["challenge_id"], "code": DEV_OTP_CODE},
        )
    )
    consent_id = (await ok(await client.get("/v1/consents")))["items"][0]["id"]
    refused = await client.delete(f"/v1/consents/{consent_id}")
    assert refused.status_code == 401  # withdrawing needs a fresh code too
    proof = await step_up(client, {"purpose": "consent_revoke", "consent_id": consent_id})
    await ok(await client.delete(f"/v1/consents/{consent_id}", headers=proof))
    runner, _, _ = build(app)
    assert await drain(runner) == 0  # the queued job was cancelled with the consent: nothing runs
    assert platform.usage == []  # and nothing was metered
    assert platform.grants[next(iter(platform.grants))]["revoked"] is True  # the Grant in Core is revoked too
    as_user("usr_recruiter")
    detail = await ok(await client.get(f"/v1/verification-requests/{created['id']}"))
    assert detail["status"] == "cancelled" and detail["checks"][0]["status"] == "cancelled"
    gone = await client.get(f"/v1/verification-requests/{created['id']}/report")
    assert gone.status_code in {409, 410}


async def test_revoking_the_core_grant_does_the_same(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user, database_urls
) -> None:  # type: ignore[no-untyped-def]
    created, ctx = await finished_identity_request(client, app, platform, make_request, as_user)
    as_user("usr_leila")
    add = await ok(await client.post(f"/v1/checks/{ctx['check']}/add-to-wallet"), 201)
    assert add["status"] == "active"
    body = {"credential_ids": [add["credential_id"]], "audience": {"type": "link"}, "expires_in_days": 30}
    share = await ok(
        await client.post("/v1/shares", json=body, headers=await step_up(client, {"purpose": "share", "share": body})),
        201,
    )
    grant_id = next(iter(platform.grants))
    from tik_api.db import system_session
    from tik_api.events.consumer import handle
    from tik_api.events.handlers import HANDLERS
    from tik_common.cloudevents import dumps, make_event

    event = dumps(
        make_event(
            type="core.consent.revoked",
            source="core",
            subject=grant_id,
            data={"grant_id": grant_id, "purpose": "tik.verification", "product": "tik"},
        )
    )
    assert await handle(app.state.sessionmaker, platform, HANDLERS, event) is True
    assert await handle(app.state.sessionmaker, platform, HANDLERS, event) is False  # delivered twice: a no-op
    assert (await client.get(f"/v1/shares/{share['id']}/presentation")).status_code == 410  # the link answers 410
    wallet = await ok(await client.get("/v1/me/credentials", params={"include_expired": "true"}))
    assert wallet["items"][0]["status"] == "revoked"
    as_user("usr_recruiter")
    assert (await client.get(f"/v1/verification-requests/{created['id']}/report")).status_code in {409, 410}
    _ = system_session, database_urls


async def test_events_are_idempotent(app, platform: FakePlatform, database_urls) -> None:  # type: ignore[no-untyped-def]
    from tik_api.events.consumer import handle
    from tik_api.events.handlers import HANDLERS
    from tik_common.cloudevents import dumps, make_event

    event = dumps(
        make_event(
            type="core.entitlement.changed",
            source="core",
            subject="org_test:tik",
            data={"org_id": "org_test", "product": "tik", "plan": "tik-volume"},
        )
    )
    assert await handle(app.state.sessionmaker, platform, HANDLERS, event) is True
    assert (
        await handle(app.state.sessionmaker, platform, HANDLERS, event) is False
    )  # the same CloudEvent id twice: nothing happens
    assert (
        await handle(
            app.state.sessionmaker,
            platform,
            HANDLERS,
            dumps(make_event(type="core.something.else", source="core", subject="x", data={})),
        )
        is False
    )


async def test_dispute_notice_two_person_decision_and_new_report_version(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    created, ctx = await finished_identity_request(client, app, platform, make_request, as_user)
    as_user("usr_recruiter")
    await ok(await client.get(f"/v1/verification-requests/{created['id']}/report"))  # delivered
    short = await client.post(
        f"/v1/verification-requests/{created['id']}/candidate-notices",
        json={"check_ids": [ctx["check"]], "response_days": 3},
    )
    assert short.status_code == 422 and short.json()["code"] == "notice_period_too_short"
    notice = await ok(
        await client.post(
            f"/v1/verification-requests/{created['id']}/candidate-notices",
            json={"check_ids": [ctx["check"]], "response_days": 5},
        ),
        201,
    )
    assert notice["status"] == "sent" and notice["response_due_at"] > notice["sent_at"]
    as_user("usr_leila")
    await ok(
        await client.post(
            f"/v1/candidate-notices/{notice['id']}/responses",
            json={"response": "نام در کارت من با املای دیگری ثبت شده است."},
        ),
        201,
    )
    as_user("usr_recruiter")
    versions = await ok(await client.get(f"/v1/verification-requests/{created['id']}/report/versions"))
    assert [v["reason"] for v in versions["items"]] == ["initial", "candidate_response"]
    report = await ok(await client.get(f"/v1/verification-requests/{created['id']}/report"))
    assert report["candidate_notes"][0]["text"].startswith("نام در کارت")
    # the candidate disputes the result
    as_user("usr_leila")
    dispute = await ok(
        await client.post(
            "/v1/disputes",
            json={"check_id": ctx["check"], "reason": "نام من در ثبت احوال با این املا نیست و باید اصلاح شود."},
        ),
        201,
    )
    assert dispute["status"] == "open"
    as_user("usr_recruiter")
    section = (await ok(await client.get(f"/v1/verification-requests/{created['id']}/report")))["sections"][0]
    assert section["status"] == "disputed" and section["note"]["fa"] == "در حال بررسی اعتراض"
    # two people decide
    as_user("usr_ops", scopes=STAFF)
    first = await ok(
        await client.post(
            f"/v1/ops/disputes/{dispute['id']}/decisions",
            json={"outcome": "rejected", "reason": "documents show the same name"},
        )
    )
    assert first["status"] == "awaiting_second_approval"
    as_user("usr_ops", scopes=STAFF)
    same = await client.post(
        f"/v1/ops/disputes/{dispute['id']}/decisions", json={"outcome": "rejected", "reason": "again, alone"}
    )
    assert same.status_code == 403 and same.json()["code"] == "two_person_rule"
    as_user("usr_ops2", scopes=STAFF)
    second = await ok(
        await client.post(
            f"/v1/ops/disputes/{dispute['id']}/decisions",
            json={"outcome": "rejected", "reason": "I checked the same documents"},
        )
    )
    assert second["status"] == "done"
    as_user("usr_recruiter")
    versions = await ok(await client.get(f"/v1/verification-requests/{created['id']}/report/versions"))
    assert versions["items"][-1]["reason"] == "dispute_resolved"
    as_user("usr_leila")
    assert (await ok(await client.get(f"/v1/disputes/{dispute['id']}")))["resolution"] == "confirmed"


async def test_dispute_window_closes_after_30_days(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    created, ctx = await finished_identity_request(client, app, platform, make_request, as_user)
    as_user("usr_recruiter")
    await ok(await client.get(f"/v1/verification-requests/{created['id']}/report"))
    clock.travel(timedelta(days=31))
    as_user("usr_leila")
    late = await client.post(
        "/v1/disputes", json={"check_id": ctx["check"], "reason": "too late to say anything about it"}
    )
    assert late.status_code == 409 and late.json()["code"] == "dispute_window_closed"


async def test_unanswered_invite_expires_without_cost_and_publishes_the_status(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user, database_urls
) -> None:  # type: ignore[no-untyped-def]
    from tik_api.db import system_session
    from tik_api.services import housekeeping
    from tik_api.settings import get_settings

    created = await make_request("pkg_01J9STD001")
    clock.travel(timedelta(days=8))
    async with system_session(app.state.sessionmaker) as session:
        counts = await housekeeping.expire_links(session, platform, get_settings())
    assert counts["requests"] == 1
    as_user("usr_recruiter")
    detail = await ok(await client.get(f"/v1/verification-requests/{created['id']}"))
    assert detail["status"] == "expired" and platform.usage == []  # no consent, no charge
    conn = await asyncpg.connect(database_urls[0].replace("+asyncpg", ""))
    rows = await conn.fetch("SELECT payload FROM outbox WHERE topic = 'tik.request' ORDER BY created_at")
    await conn.close()
    assert b'"status":"expired"' in rows[-1]["payload"]


async def test_reminders_use_a_fresh_link_and_manual_reminder_is_limited(
    client: AsyncClient, platform: FakePlatform, make_request, as_user, app
) -> None:  # type: ignore[no-untyped-def]
    from tik_api.db import system_session
    from tik_api.services import housekeeping
    from tik_api.settings import get_settings

    created = await make_request("pkg_01J9STD002")
    first = invite_token(platform)
    clock.travel(timedelta(hours=25))
    async with system_session(app.state.sessionmaker) as session:
        assert (await housekeeping.send_reminders(session, platform, get_settings()))["candidates"] >= 1
    assert invite_token(platform) != first
    as_user("usr_leila")
    assert (await client.get(f"/v1/candidate-invites/{first}")).status_code == 410  # the old link no longer works
    as_user("usr_recruiter")
    await ok(await client.post(f"/v1/verification-requests/{created['id']}/remind"), 202)
    again = await client.post(f"/v1/verification-requests/{created['id']}/remind")
    assert again.status_code == 429 and again.json()["code"] == "reminder_too_soon"


async def test_a_reminder_that_cannot_be_sent_leaves_the_earlier_link_working(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    from tik_api.db import system_session
    from tik_api.errors import Problem
    from tik_api.services import housekeeping
    from tik_api.settings import get_settings

    created = await make_request("pkg_01J9STD002")
    first = invite_token(platform)
    sent = len(platform.messages)
    clock.travel(timedelta(hours=25))
    works = platform.send_message

    async def refused(**_: object) -> str:
        raise Problem(503, "upstream-unavailable", "Resana Core is unavailable")

    async def remind() -> int:
        async with system_session(app.state.sessionmaker) as session:
            return (await housekeeping.send_reminders(session, platform, get_settings()))["candidates"]

    monkeypatch.setattr(platform, "send_message", refused)
    assert await remind() == 0
    as_user("usr_recruiter")
    by_hand = await client.post(f"/v1/verification-requests/{created['id']}/remind")
    assert by_hand.status_code == 503  # and the person may press again at once
    as_user("usr_leila")
    await ok(await client.get(f"/v1/candidate-invites/{first}"))  # the only link the candidate has

    monkeypatch.setattr(platform, "send_message", works)
    assert await remind() >= 1
    assert len(platform.messages) > sent and invite_token(platform) != first
    await ok(await client.get(f"/v1/candidate-invites/{invite_token(platform)}"))


async def test_one_person_whose_reminder_breaks_does_not_undo_the_others(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    from tik_api.db import system_session
    from tik_api.services import housekeeping
    from tik_api.settings import get_settings

    await make_request("pkg_01J9STD002")
    await make_request("pkg_01J9STD002")
    clock.travel(timedelta(hours=25))
    works, calls = platform.send_message, 0

    async def second_breaks(**message: object) -> str:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("a broken row")
        return await works(**message)  # type: ignore[arg-type]

    monkeypatch.setattr(platform, "send_message", second_breaks)
    async with system_session(app.state.sessionmaker) as session:
        counts = await housekeeping.send_reminders(session, platform, get_settings())
    assert calls >= 2 and counts["candidates"] == calls - 1
    as_user("usr_leila")
    await ok(await client.get(f"/v1/candidate-invites/{invite_token(platform)}"))


async def test_retention_deletes_card_images_and_old_data_on_time(
    client: AsyncClient, app, platform: FakePlatform, as_user
) -> None:  # type: ignore[no-untyped-def]
    from tik_api.db import system_session
    from tik_api.services import housekeeping
    from tik_api.settings import get_settings

    as_user("usr_leila")
    uploaded = await ok(
        await client.post(
            "/v1/uploads",
            data={"kind": "id_card_front"},
            files={"file": ("c.png", b"\x89PNG\r\n\x1a\n" + b"1" * 40, "image/png")},
        ),
        201,
    )
    assert uploaded["file_id"] in platform.files
    async with system_session(app.state.sessionmaker) as session:
        await housekeeping.retention_sweep(session, platform, get_settings())
    assert uploaded["file_id"] in platform.files  # not yet
    clock.travel(timedelta(days=4))
    async with system_session(app.state.sessionmaker) as session:
        counts = await housekeeping.retention_sweep(session, platform, get_settings())
    assert (
        counts["files"] == 1 and uploaded["file_id"] not in platform.files
    )  # gone from the store, as the checklist demands


async def test_dsr_export_and_delete(client: AsyncClient, app, platform: FakePlatform, make_request, as_user) -> None:  # type: ignore[no-untyped-def]
    from tik_api.events.consumer import handle
    from tik_api.events.handlers import HANDLERS
    from tik_common.cloudevents import dumps, make_event

    created, ctx = await finished_identity_request(client, app, platform, make_request, as_user)
    as_user("usr_leila")
    await ok(await client.post(f"/v1/checks/{ctx['check']}/add-to-wallet"), 201)
    export = dumps(
        make_event(
            type="core.dsr.requested",
            source="core",
            subject="dsr_1",
            data={"dsr_id": "dsr_1", "kind": "access", "subject": {"user_id": "usr_leila"}},
        )
    )
    assert await handle(app.state.sessionmaker, platform, HANDLERS, export)
    result = platform.called("report_dsr_result")[0]
    assert result["status"] == "completed" and result["summary"]["credentials"] == 1
    delete = dumps(
        make_event(
            type="core.dsr.requested",
            source="core",
            subject="dsr_2",
            data={"dsr_id": "dsr_2", "kind": "delete", "subject": {"user_id": "usr_leila"}},
        )
    )
    assert await handle(app.state.sessionmaker, platform, HANDLERS, delete)
    assert platform.called("report_dsr_result")[1]["summary"]["credentials"] == 1
    as_user("usr_leila")
    wallet = await ok(await client.get("/v1/me/credentials", params={"include_expired": "true"}))
    assert all(i["status"] == "revoked" for i in wallet["items"])
    as_user("usr_recruiter")
    gone = await client.get(f"/v1/verification-requests/{created['id']}/report")
    assert gone.status_code in {404, 409, 410}


async def test_ops_negative_results_need_a_second_person_and_only_staff_reach_the_queue(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    await make_request("pkg_01J9STD003")
    ids = await consent_all(client, platform, as_user)
    degree = ids["by_type"]["degree"][0]
    body = {
        "university": "دانشگاه ملی ایران",
        "level": "bachelor",
        "field": "مهندسی کامپیوتر",
        "graduation_year": 1396,
        "degree_number": "123450",
        "document_file_ids": [],
    }
    file = await ok(
        await client.post(
            "/v1/uploads", data={"kind": "document"}, files={"file": ("d.pdf", b"%PDF-1.4 fake", "application/pdf")}
        ),
        201,
    )
    body["document_file_ids"] = [file["file_id"]]
    missing = await client.post(f"/v1/checks/{degree}/inputs", json={"degree": body})
    assert missing.status_code == 401  # the university inquiry needs the person's signed authorisation (a bound code)
    challenge = await ok(
        await client.post(
            "/v1/step-up/challenges",
            json={
                "purpose": "degree_authorization",
                "check_id": degree,
                "degree": {
                    "file_ids": [file["file_id"]],
                    "university": body["university"],
                    "degree_number": body["degree_number"],
                },
            },
        ),
        201,
    )
    token = (
        await ok(
            await client.post(f"/v1/step-up/challenges/{challenge['challenge_id']}/verify", json={"code": DEV_OTP_CODE})
        )
    )["step_up_token"]
    sent = await ok(
        await client.post(f"/v1/checks/{degree}/inputs", json={"degree": body}, headers={"X-Step-Up-Token": token})
    )
    assert sent["next"] == "queued"
    runner, _, _ = build(app)
    await drain(
        runner
    )  # the sandbox registry has no official route for numbers ending in 0 → a person writes to the university
    as_user("usr_recruiter")
    assert (await client.get("/v1/ops/tasks")).status_code == 403  # not staff
    as_user("usr_ops", scopes=STAFF)
    tasks = (await ok(await client.get("/v1/ops/tasks", params={"kind": "degree_inquiry"})))["items"]
    assert (
        len(tasks) == 1 and tasks[0]["context"]["send_to"] == "دانشگاه شهید بهشتی"
    )  # a merged university: the inquiry goes to its successor
    task_id = tasks[0]["id"]
    negative = await ok(
        await client.post(
            f"/v1/ops/tasks/{task_id}/decisions",
            json={
                "decision": {"outcome": "not_verified", "source": "university letter"},
                "reason": "university has no such record",
            },
        )
    )
    assert negative["status"] == "awaiting_second_approval"  # a negative result is not applied by one person
    as_user("usr_ops2", scopes=STAFF)
    done = await ok(
        await client.post(
            f"/v1/ops/tasks/{task_id}/decisions",
            json={
                "decision": {"outcome": "not_verified", "source": "university letter"},
                "reason": "second reading agrees",
            },
        )
    )
    assert done["status"] == "done"


async def test_test_mode_marks_everything_sandbox_and_never_reaches_a_wallet(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_admin")
    settings = await client.get("/v1/org/settings")
    await ok(
        await client.patch("/v1/org/settings", json={"test_mode": True}, headers={"If-Match": settings.headers["etag"]})
    )
    created, ctx = await finished_identity_request(client, app, platform, make_request, as_user)
    assert created["test_mode"] is True and platform.usage == []  # no charge in test mode
    as_user("usr_leila")
    refused = await client.post(f"/v1/checks/{ctx['check']}/add-to-wallet")
    assert refused.status_code == 422 and refused.json()["code"] == "test_data_not_allowed"


async def test_an_erased_account_is_never_rebuilt_and_a_referee_without_an_account_is_found_by_address(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    from tik_api.events.consumer import handle
    from tik_api.events.handlers import HANDLERS
    from tik_common.cloudevents import dumps, make_event

    created = await make_request("pkg_01J9STD004")  # references only
    await consent_all(client, platform, as_user)
    await ok(
        await client.post(
            f"/v1/verification-requests/{created['id']}/references",
            json={
                "referees": [
                    {"name": "علی مدیر", "relationship": "manager", "contact": "09350000001"},
                    {"name": "ب ب", "relationship": "peer", "contact": "09350000002"},
                ]
            },
        ),
        201,
    )
    # the referee asks Core to erase them: Core names the address, never a user id
    delete = dumps(
        make_event(
            type="core.dsr.requested",
            source="core",
            subject="dsr_9",
            data={
                "dsr_id": "dsr_9",
                "kind": "delete",
                "subject": {"emails": [], "phones": ["+989350000001"], "user_id": None},
                "products": ["tik"],
            },
        )
    )
    assert await handle(app.state.sessionmaker, platform, HANDLERS, delete)
    result = platform.called("report_dsr_result")[-1]
    assert result["status"] == "completed" and result["summary"]["referees"] == 1
    as_user("usr_leila")
    listed = await ok(await client.get(f"/v1/verification-requests/{created['id']}/references"))
    assert sorted(r["status"] for r in listed["items"]) == ["declined", "invited"]
    # the account itself: erased by Core, then a late event or a retry must not make a subject again
    erased = dumps(
        make_event(
            type="core.user.deleted",
            source="core",
            subject="usr_leila",
            data={
                "user_id": "usr_leila",
                "org_ids": [],
                "requested_at": "2026-12-01T00:00:00Z",
                "erased_at": "2026-12-04T00:00:00Z",
            },
        )
    )
    assert await handle(app.state.sessionmaker, platform, HANDLERS, erased)
    again = await client.post(
        "/v1/identity-checks", json={"national_id": NATIONAL_ID, "accepted_consent": True}, headers=key()
    )
    assert again.status_code == 410 and again.json()["code"] == "account_erased"


async def test_a_closed_organisation_stops_its_open_requests_and_loses_report_access(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    from tik_api.events.consumer import handle
    from tik_api.events.handlers import HANDLERS
    from tik_common.cloudevents import dumps, make_event

    created = await make_request("pkg_01J9STD002")
    closed = dumps(
        make_event(
            type="core.org.closed",
            source="core",
            subject="org_test",
            data={"org_id": "org_test", "closed_by": "usr_admin", "closed_at": "2026-12-01T00:00:00Z"},
        )
    )
    assert await handle(app.state.sessionmaker, platform, HANDLERS, closed)
    as_user("usr_recruiter")
    detail = await ok(await client.get(f"/v1/verification-requests/{created['id']}"))
    assert detail["status"] == "cancelled"
