"""A candidate can reuse a credential after consent without a second paid check."""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from tests.integration.conftest import invite_token, key, ok, step_up
from tests.integration.test_employer_flow import consent_all
from tests.integration.test_lifecycle import finished_identity_request
from tik_api.db import system_session
from tik_api.domain import disclosure
from tik_api.models.core import Check, CheckConsent
from tik_api.models.wallet import Credential, Share
from tik_api.platform.fake import FakePlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
async def reuse(
    client: AsyncClient, app: Any, platform: FakePlatform, make_request: Callable[..., Any], as_user: Callable[..., Any]
) -> dict[str, str]:
    _, done = await finished_identity_request(client, app, platform, make_request, as_user)
    as_user("usr_leila")
    card = await ok(await client.post(f"/v1/checks/{done['check']}/add-to-wallet"), 201)
    assert card["environment"] == "sandbox"
    as_user("usr_admin")
    config = await client.get("/v1/org/settings")
    await ok(
        await client.patch("/v1/org/settings", json={"test_mode": True}, headers={"If-Match": config.headers["etag"]})
    )
    request = await make_request("pkg_01J9STD002")
    ids = await consent_all(client, platform, as_user)
    return dict(
        purpose="share",
        credential_id=card["credential_id"],
        check_id=ids["by_type"]["identity"][0],
        invite_token=invite_token(platform),
        request=request["id"],
    )


async def test_reuse_exact_otp_no_duplicate_consent_no_charge_and_revocable(
    client: AsyncClient,
    app: Any,
    platform: FakePlatform,
    reuse: dict[str, str],
) -> None:
    request_id = reuse.pop("request")
    endpoint = f"/v1/checks/{reuse['check_id']}/fulfill-with-credential"
    body = {"credential_id": reuse["credential_id"]}
    before = len(platform.usage)
    grants = len(platform.grants)
    assert (await client.post(endpoint, json=body, headers=key())).status_code == 401
    proof = await step_up(client, reuse)
    answer = await ok(await client.post(endpoint, json=body, headers={**proof, **key()}))
    assert answer["status"] == "fulfilled_by_credential"
    assert answer["result"] == "verified"
    assert len(platform.usage) == before
    assert len(platform.grants) == grants
    assert (await client.post(endpoint, json=body, headers={**proof, **key()})).status_code == 409
    async with system_session(app.state.sessionmaker) as session:
        check = await session.get(Check, reuse["check_id"])
        assert check and check.billed_at is None and check.started_at is None
        receipt = (await session.scalars(select(CheckConsent).where(CheckConsent.request_id == request_id))).one()
        assert receipt.id == check.consent_id
        sid = (await session.scalars(select(Share))).one()
        assert sid.state == "active"
        assert sid.disclosed_fields == {reuse["credential_id"]: disclosure.minimal_fields("identity")}
        assert sid.audience == {"type": "org", "org_id": check.tenant_id}
        assert sid.id in check.evidence_refs
        cid = receipt.id
    withdrawal = await step_up(client, {"purpose": "consent_revoke", "consent_id": cid})
    await ok(await client.delete(f"/v1/consents/{cid}", headers=withdrawal))
    async with system_session(app.state.sessionmaker) as session:
        share = (await session.scalars(select(Share))).one()
        assert share.revoked_at is not None
        original = await session.get(Credential, reuse["credential_id"])
        assert original and original.status == "active"


async def test_reuse_belongs_to_person_and_exact_check(
    client: AsyncClient,
    app: Any,
    platform: FakePlatform,
    reuse: dict[str, str],
    as_user: Callable[..., Any],
    make_request: Callable[..., Any],
) -> None:
    reuse.pop("request")
    challenge = "/v1/step-up/challenges"
    as_user("usr_nima")
    assert (await client.post(challenge, json=reuse)).status_code == 404
    as_user("usr_leila")
    proof = await step_up(client, reuse)
    await make_request("pkg_01J9STD002")
    other = (await consent_all(client, platform, as_user))["by_type"]["identity"][0]
    assert (await client.post(challenge, json={**reuse, "invite_token": invite_token(platform)})).status_code == 404
    refused = await client.post(
        f"/v1/checks/{other}/fulfill-with-credential",
        json={"credential_id": reuse["credential_id"]},
        headers={**proof, **key()},
    )
    assert refused.status_code == 401
    async with system_session(app.state.sessionmaker) as session:
        assert await session.scalar(select(Share)) is None
        for check_id in (other, reuse["check_id"]):
            check = await session.get(Check, check_id)
            assert check and check.status == "awaiting_input"


async def test_withdrawal_before_confirmation_never_publishes_a_share(
    client: AsyncClient, app: Any, reuse: dict[str, str]
) -> None:
    reuse.pop("request")
    proof = await step_up(client, reuse)
    async with system_session(app.state.sessionmaker) as session:
        check = await session.get(Check, reuse["check_id"])
        assert check and check.consent_id
        consent_id = check.consent_id
    withdrawal = await step_up(client, {"purpose": "consent_revoke", "consent_id": consent_id})
    await ok(await client.delete(f"/v1/consents/{consent_id}", headers=withdrawal))
    response = await client.post(
        f"/v1/checks/{reuse['check_id']}/fulfill-with-credential",
        headers={**proof, **key()},
        json={"credential_id": reuse["credential_id"]},
    )
    assert response.status_code == 409
    async with system_session(app.state.sessionmaker) as session:
        assert await session.scalar(select(Share)) is None


async def test_original_pending_share_workflow_remains_available(
    client: AsyncClient,
    app: Any,
    reuse: dict[str, str],
    make_request: Callable[..., Any],
    as_user: Callable[..., Any],
) -> None:
    pending = await make_request("pkg_01J9STD002")
    check_id = pending["checks"][0]["id"]
    as_user("usr_leila")
    async with system_session(app.state.sessionmaker) as session:
        check = await session.get(Check, check_id)
        assert check and check.status == "pending_consent"
        recipient = check.tenant_id
    body = {
        "credential_ids": [reuse["credential_id"]],
        "audience": {"type": "org", "org_id": recipient},
        "expires_in_days": 30,
    }
    proof = await step_up(client, {"purpose": "share", "share": body})
    answer = await ok(
        await client.post(
            f"/v1/checks/{check_id}/fulfill-with-credential",
            headers={**proof, **key()},
            json={"credential_id": reuse["credential_id"]},
        )
    )
    assert answer["status"] == "fulfilled_by_credential"
    async with system_session(app.state.sessionmaker) as session:
        grant = (await session.scalars(select(CheckConsent).where(CheckConsent.request_id == pending["id"]))).one()
        assert grant.check_ids == [check_id]
        assert grant.snapshot["kind"] == "credential_share"
