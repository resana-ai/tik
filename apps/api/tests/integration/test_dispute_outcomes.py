"""Staff and candidate actions must agree on the lifecycle of a disputed credential."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.conftest import ok
from tests.integration.test_lifecycle import STAFF, finished_identity_request
from tik_api import clock
from tik_api.db import system_session
from tik_api.models.wallet import Credential
from tik_api.services import housekeeping
from tik_api.settings import get_settings

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
async def disputed(client: AsyncClient, app: Any, platform: Any, make_request: Any, as_user: Any) -> tuple[str, str]:
    _, ctx = await finished_identity_request(client, app, platform, make_request, as_user)
    as_user("usr_leila")
    card = await ok(await client.post(f"/v1/checks/{ctx['check']}/add-to-wallet"), 201)
    d = await ok(
        await client.post(
            "/v1/disputes",
            json={"check_id": ctx["check"], "reason": "My second family name was missing on the extracted record."},
        ),
        201,
    )
    path = f"/v1/me/credentials/{card['credential_id']}"
    assert (await ok(await client.get(path)))["status"] == "suspended"
    return d["id"], path


@pytest.mark.parametrize("delete", [False, True])
async def test_withdraw_releases_only_a_still_suspended_credential(disputed, client: AsyncClient, as_user, delete):
    dispute, card = disputed
    url = f"/v1/disputes/{dispute}"
    as_user("usr_other")
    assert (await client.get(url)).status_code == 404
    assert (await client.delete(url)).status_code == 404
    as_user("usr_leila")
    if delete:
        assert (await client.delete(card)).status_code == 204
    assert (await client.delete(url)).status_code == 204
    assert (await ok(await client.get(url)))["status"] == "withdrawn"
    assert (await client.delete(url)).status_code == 409
    assert (await ok(await client.get(card)))["status"] == ("revoked" if delete else "active")
    as_user("usr_ops", scopes=STAFF)
    assert (await ok(await client.get("/v1/ops/disputes")))["items"] == []
    assert (
        await client.post(f"/v1/ops/disputes/{dispute}/decisions", json={"outcome": "upheld", "reason": "Closed case"})
    ).status_code == 409


async def test_withdraw_does_not_extend_expiry(disputed, client: AsyncClient, app):
    dispute, card = disputed
    expires = clock.now() + timedelta(minutes=5)
    async with system_session(app.state.sessionmaker) as db:
        credential = await db.get(Credential, card.split("/")[-1])
        assert credential and credential.status == "suspended"
        credential.expires_at = expires
    clock.travel(timedelta(minutes=6))
    assert (await client.delete(f"/v1/disputes/{dispute}")).status_code == 204
    assert (await ok(await client.get(card)))["status"] == "expired"
    async with system_session(app.state.sessionmaker) as db:
        closed = await db.get(Credential, card.split("/")[-1])
        assert closed and closed.expires_at == expires


@pytest.mark.parametrize("correct", [False, True])
async def test_add_evidence_then_two_distinct_reviewers_resolve_the_same_proposal(
    disputed, client: AsyncClient, app, platform, as_user, correct
):
    dispute, card = disputed
    file = await ok(
        await client.post(
            "/v1/uploads",
            data={"kind": "document"},
            files={"file": ("evidence.pdf", b"%PDF-1.4 proof", "application/pdf")},
        ),
        201,
    )
    evidence = {"file_ids": [file["file_id"]]}
    url = f"/v1/disputes/{dispute}/evidence"
    as_user("usr_other")
    assert (await client.post(url, json=evidence)).status_code == 404
    as_user("usr_leila")
    assert (await ok(await client.post(url, json=evidence)))["evidence_count"] == 1
    clock.travel(timedelta(days=11))
    async with system_session(app.state.sessionmaker) as session:
        assert (await housekeeping.sla_check(session, platform, get_settings()))["disputes"] == 1
        assert (await housekeeping.sla_check(session, platform, get_settings()))["disputes"] == 0
    queue = "/v1/ops/disputes"
    assert (await client.get(queue)).status_code == 403
    as_user("usr_ops", scopes=STAFF)
    task = (await ok(await client.get(queue)))["items"][0]
    assert task["overdue"] and task["evidence"] == 1 and task["id"] == dispute
    detail = f"/v1/ops/tasks/{task['task_id']}"
    assert (await ok(await client.post(detail + "/claim")))["assignee"] == "usr_ops"
    as_user("usr_ops2", scopes=STAFF)
    assert (await client.post(detail + "/claim")).status_code == 409
    as_user("usr_ops", scopes=STAFF)
    decide = f"{queue}/{dispute}/decisions"
    body: dict[str, Any] = {
        "outcome": "upheld",
        "note": "Identity reviewed",
        "reason": "The original evidence supports this correction",
    }
    if correct:
        body["correction"] = {"name": "Sam River"}
    proposal = await ok(await client.post(decide, json=body))
    assert proposal["status"] == "awaiting_second_approval"
    assert (await client.post(decide, json=body)).status_code == 403
    as_user("usr_ops2", scopes=STAFF)
    assert (await client.post(decide, json={**body, "note": "Different decision"})).status_code == 409
    assert (await ok(await client.get(detail)))["proposal"]["by"] == "usr_ops"
    assert (await ok(await client.post(decide, json=body)))["status"] == "done"
    assert (await client.post(decide, json=body)).status_code == 409
    row = (await ok(await client.get(queue, params={"status": "upheld"})))["items"][0]
    assert row["task_id"] == task["task_id"]
    as_user("usr_leila")
    assert (await client.post(url, json=evidence)).status_code == 409
    assert (await ok(await client.get(card)))["status"] == ("active" if correct else "revoked")
