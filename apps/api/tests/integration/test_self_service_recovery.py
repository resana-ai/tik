"""A check belongs to its applicant for the whole retry and consent lifecycle."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from tests.integration.conftest import ok, step_up
from tests.integration.test_identity_flow import confirm, start_identity
from tests.integration.worker import build
from tik_api import clock
from tik_api.db import system_session
from tik_api.models.core import Check, CheckJob
from tik_api.models.people import OpsTask
from tik_checks.api import ApiError

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_account_step_up_is_bound_to_self_check_language_and_type(client, platform, as_user):
    as_user("usr_leila")
    request = {"type": "reference", "accepted_consent": True, "lang": "en"}
    assert (await client.post("/v1/self-checks", json={**request, "accepted_consent": False})).status_code == 422
    assert (await client.post("/v1/self-checks", json=request)).status_code == 401
    proof = await step_up(client, {"purpose": "consent", "self_check_type": "reference", "lang": "fa"})
    assert (await client.post("/v1/self-checks", json=request, headers=proof)).status_code == 401
    assert (await ok(await client.get("/v1/self-checks")))["items"] == []
    proof = await step_up(client, {"purpose": "consent", "self_check_type": "reference", "lang": "en"})
    created = await ok(await client.post("/v1/self-checks", json=request, headers=proof), 201)
    assert created["next"] == "referees"
    path = "/v1/self-checks/" + created["id"]
    assert (await ok(await client.get(path)))["type"] == "reference"
    assert len((await ok(await client.get("/v1/self-checks")))["items"]) == 1
    assert platform.usage == []
    as_user("usr_recruiter")
    assert (await client.get(path)).status_code == 404
    assert (await ok(await client.get("/v1/self-checks")))["items"] == []


@pytest.mark.parametrize("resolution", ["retry", "failed", "manual_review", "withdraw"])
async def test_retry_timer_preserves_one_check_and_terminal_outcome(client, app, platform, as_user, resolution):
    as_user("usr_leila")
    started = await start_identity(client)
    await confirm(client, started)
    runner, _, _ = build(app)
    api = runner.api
    cid = started["id"]
    try:
        assert await api.claim(["degree"]) is None
        first = await api.claim(["identity"])
        assert first and first["check_id"] == cid
        body = {"job_id": first["job_id"], "environment": "sandbox", "outcome": "retry", "reason_code": "pending"}
        await api.result(cid, body)
        assert await api.claim(["identity"]) is None
        with pytest.raises(ApiError) as already:
            await api.result(cid, body)
        assert already.value.status == 409
        clock.travel(timedelta(minutes=10))
        retry = await api.claim(["identity"])
        assert retry and retry["job_id"] == first["job_id"]
        assert retry["attempt"] == first["attempt"] + 1
        assert retry["idempotency_key"] != first["idempotency_key"]
        if resolution == "withdraw":
            consent = (await ok(await client.get("/v1/consents")))["items"][0]
            proof = await step_up(client, {"purpose": "consent_revoke", "consent_id": consent["id"]})
            await ok(await client.delete("/v1/consents/" + consent["id"], headers=proof))
            with pytest.raises(ApiError) as revoked:
                await api.result(cid, {**body, "outcome": "completed", "result": "verified"})
            assert revoked.value.status == 410
        else:
            if resolution == "retry":
                clock.travel(timedelta(hours=72))
            await api.result(cid, {**body, "outcome": resolution, "ops_kind": "identity_fallback_review"})
        async with system_session(app.state.sessionmaker) as db:
            row = await db.get(Check, cid)
            job = await db.get(CheckJob, first["job_id"])
            assert row and job
            tasks = (await db.scalars(select(OpsTask).where(OpsTask.check_id == cid))).all()
            if resolution == "retry":
                assert row.result == "unable_to_verify" and row.reason_code == "no_response"
                assert job.status == "failed" and not tasks
            elif resolution == "withdraw":
                assert job.status == "cancelled"
                assert row.result != "verified" and not tasks
            else:
                assert row.status == "manual_review" and not row.result
                assert len(tasks) == 1 and tasks[0].kind == "identity_fallback_review"
        assert not platform.usage
        assert await api.claim(["identity"]) is None
        assert not (await ok(await client.get("/v1/me/credentials")))["items"]
    finally:
        await api.aclose()
