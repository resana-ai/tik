"""Deferred Core grants must replay exactly the consented subset, never the other checks."""

from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.conftest import invite_token, ok, step_up
from tik_api.db import system_session
from tik_api.errors import Problem
from tik_api.models.core import CheckConsent
from tik_api.platform.fake import FakePlatform
from tik_api.services import housekeeping

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.mark.parametrize("deferred", ["repeat", "lost_ack", "withdrawn", "missing"])
async def test_pending_grant_keeps_the_same_request_and_decision(
    client: AsyncClient,
    app: Any,
    platform: FakePlatform,
    make_request: Any,
    as_user: Any,
    monkeypatch: pytest.MonkeyPatch,
    deferred: str,
) -> None:
    request = await make_request("pkg_01J9STD003")
    choices = {c["type"]: c["id"] for c in request["checks"]}
    as_user("usr_leila")
    payload = {
        "invite_token": invite_token(platform),
        "check_ids": [choices["identity"]],
        "decline_check_ids": [choices["degree"]],
    }
    calls: list[dict[str, Any]] = []
    original = platform.create_grant

    async def interrupted(**kwargs: Any) -> str:
        calls.append(kwargs)
        if len(calls) == 1:
            if deferred == "lost_ack":
                await original(**kwargs)
            raise Problem(503, "upstream-unavailable", "Interrupted")
        return await original(**kwargs)

    monkeypatch.setattr(platform, "create_grant", interrupted)
    proof = await step_up(client, {"purpose": "consent", **payload})
    consent = await ok(await client.post("/v1/consents", json=payload, headers=proof), 201)
    assert consent.get("core_grant_id") is None
    assert calls[0]["scope"] == ["identity"]
    if deferred == "withdrawn":
        step = await step_up(client, {"purpose": "consent_revoke", "consent_id": consent["id"]})
        assert (await client.delete("/v1/consents/" + consent["id"], headers=step)).is_success
    elif deferred == "missing":
        async with system_session(app.state.sessionmaker) as session:
            row = await session.get(CheckConsent, consent["id"])
            assert row
            row.check_ids = [*row.check_ids, "absent"]
    async with system_session(app.state.sessionmaker) as session:
        outcome = await housekeeping.sync_grants(session, platform)
    delivered = deferred in {"repeat", "lost_ack"}
    if delivered:
        assert calls[0] == calls[1]
        assert calls[0]["idempotency_key"] == f"tik-consent:{consent['id']}"
        assert outcome["created"] == 1
    else:
        assert len(calls) == 1 and outcome["created"] == 0
    async with system_session(app.state.sessionmaker) as session:
        assert (await housekeeping.sync_grants(session, platform))["created"] == 0
        stored = await session.get(CheckConsent, consent["id"])
        assert stored
        if delivered:
            assert stored.core_grant_id in platform.grants
        else:
            assert stored.core_grant_id is None
    assert len(platform.grants) == int(delivered)
