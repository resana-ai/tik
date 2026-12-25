"""The employer's request, the candidate's consent and the guarantee that no check runs without it."""

import json

import asyncpg
import pytest
from httpx import AsyncClient

from tests.integration.conftest import NATIONAL_ID, invite_token, key, ok, step_up
from tik_api.platform.fake import FakePlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_a_request_needs_a_purpose(client: AsyncClient, candidate: dict[str, str], as_user) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_recruiter")
    response = await client.post(
        "/v1/verification-requests", json={"package_id": "pkg_01J9STD002", "candidate": candidate}, headers=key()
    )
    assert response.status_code == 422
    assert response.json()["type"] == "https://tik.resana.ai/problems/purpose-required"


async def test_create_request_sends_only_a_consent_invitation(
    client: AsyncClient, platform: FakePlatform, make_request
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD001")
    assert created["status"] == "awaiting_consent"
    assert [c["type"] for c in created["checks"]].count("employment") == 2
    assert all(c["status"] == "pending_consent" for c in created["checks"])
    assert created["price_estimate"] == {"amount": 9_900_000, "currency": "IRR"}
    assert created["candidate_contact"] == "0912•••4567"
    assert {m["channel"] for m in platform.messages} == {"sms", "email"}
    sms = next(m for m in platform.messages if m["channel"] == "sms")
    assert "نتیجه" not in sms["body"] and NATIONAL_ID not in sms["body"] and sms["body"].startswith("پیام جدید در تیک")
    assert platform.usage == []  # nothing is metered until a check starts
    outbox = await client.get(f"/v1/verification-requests/{created['id']}/timeline")
    assert any(e["event"] == "invite.sent" for e in outbox.json()["items"])


async def test_external_ref_is_unique_and_returns_on_events(
    client: AsyncClient, candidate: dict[str, str], as_user, database_urls
) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_recruiter")
    body = {
        "package_id": "pkg_01J9STD002",
        "purpose": "onboarding",
        "candidate": candidate,
        "external_ref": "pazira:nh_1",
    }
    created = await ok(await client.post("/v1/verification-requests", json=body, headers=key()), 201)
    again = await client.post("/v1/verification-requests", json=body, headers=key())
    assert again.status_code == 409 and again.json()["code"] == "duplicate_external_ref"
    listed = await ok(await client.get("/v1/verification-requests", params={"external_ref": "pazira:nh_1"}))
    assert [i["id"] for i in listed["items"]] == [created["id"]]
    conn = await asyncpg.connect(database_urls[0].replace("+asyncpg", ""))
    rows = await conn.fetch("SELECT payload FROM outbox WHERE topic = 'tik.request'")
    await conn.close()
    assert rows and all(b"pazira:nh_1" in r["payload"] for r in rows)


async def test_consent_needs_a_step_up_code_bound_to_the_texts(
    client: AsyncClient, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD003")
    token = invite_token(platform)
    as_user("usr_leila")
    invite = await ok(await client.get(f"/v1/candidate-invites/{token}"))
    assert invite["organization"]["name"] == "شرکت آزمایشی" and invite["official_domain"] == "tik.resana.ai"
    identity = next(c for c in invite["checks"] if c["type"] == "identity")
    assert "کد ملی" in identity["consent"]["body"] and "پس بگیرید" in identity["consent"]["body"]
    ids = [c["id"] for c in invite["checks"]]
    refused = await client.post("/v1/consents", json={"invite_token": token, "check_ids": ids})
    assert refused.status_code == 401 and refused.json()["code"] == "step_up_required"
    # a code issued for ONE check cannot confirm consent to both
    only_one = await step_up(client, {"purpose": "consent", "invite_token": token, "check_ids": ids[:1]})
    wrong = await client.post("/v1/consents", json={"invite_token": token, "check_ids": ids}, headers=only_one)
    assert wrong.status_code == 401
    proof = await step_up(client, {"purpose": "consent", "invite_token": token, "check_ids": ids})
    consent = await ok(
        await client.post("/v1/consents", json={"invite_token": token, "check_ids": ids}, headers=proof), 201
    )
    assert consent["core_grant_id"] and set(consent["check_ids"]) == set(ids)
    assert platform.grants[consent["core_grant_id"]]["purpose"] == "tik.verification"
    as_user("usr_recruiter")
    detail = await ok(await client.get(f"/v1/verification-requests/{created['id']}"))
    assert detail["status"] == "in_progress" and all(c["status"] == "awaiting_input" for c in detail["checks"])


async def test_each_check_is_consented_to_separately_and_a_decline_stops_nothing_else(
    client: AsyncClient, platform: FakePlatform, make_request, as_user, database_urls
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD003")
    token = invite_token(platform)
    as_user("usr_leila")
    invite = await ok(await client.get(f"/v1/candidate-invites/{token}"))
    identity, degree = (next(c["id"] for c in invite["checks"] if c["type"] == t) for t in ("identity", "degree"))
    proof = await step_up(client, {"purpose": "consent", "invite_token": token, "check_ids": [identity]})
    payload = {"invite_token": token, "check_ids": [identity], "decline_check_ids": [degree]}
    swapped = await client.post("/v1/consents", json=payload, headers=proof)
    assert swapped.status_code == 401
    proof = await step_up(client, {"purpose": "consent", **payload})
    consent = await ok(await client.post("/v1/consents", json=payload, headers=proof), 201)
    conn = await asyncpg.connect(database_urls[0].replace("+asyncpg", ""))
    try:
        snap = json.loads(await conn.fetchval("SELECT snapshot FROM check_consents WHERE id=$1", consent["id"]))
        assert snap["checks"] == [{"id": identity, "type": "identity"}]
        assert snap["declined_checks"] == [{"id": degree, "type": "degree"}]
        assert consent["check_ids"] == [identity]
    finally:
        await conn.close()
    as_user("usr_recruiter")
    detail = await ok(await client.get(f"/v1/verification-requests/{created['id']}"))
    states = {c["type"]: c["status"] for c in detail["checks"]}
    assert states == {"identity": "awaiting_input", "degree": "declined"}
    assert detail["consented_checks"] == 1 and detail["total_checks"] == 2


async def test_decline_only_leaves_other_checks_open_and_never_grants_access(
    client: AsyncClient, platform: FakePlatform, make_request, as_user, database_urls
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD003")
    token = invite_token(platform)
    as_user("usr_leila")
    invite = await ok(await client.get(f"/v1/candidate-invites/{token}"))
    identity, degree = (next(c["id"] for c in invite["checks"] if c["type"] == t) for t in ("identity", "degree"))
    payload = {"invite_token": token, "decline_check_ids": [degree]}
    challenge = {"purpose": "consent", **payload}
    for bad in ({"check_ids": [degree]}, {"decline_check_ids": [degree, degree]}, {"decline_check_ids": ["unknown"]}):
        assert (await client.post("/v1/step-up/challenges", json={**challenge, **bad})).status_code == 422
    assert (await client.post("/v1/consents/declines", json=payload)).status_code == 401
    proof = await step_up(client, challenge)
    swapped = await client.post(
        "/v1/consents/declines", json={**payload, "decline_check_ids": [identity]}, headers=proof
    )
    assert swapped.status_code == 401
    proof = await step_up(client, challenge)
    await ok(await client.post("/v1/consents/declines", json=payload, headers=proof))
    assert (await client.post("/v1/step-up/challenges", json=challenge)).status_code == 409
    assert not platform.grants
    reopened = await ok(await client.get(f"/v1/candidate-invites/{token}"))
    assert {c["id"]: c["status"] for c in reopened["checks"]} == {identity: "pending_consent", degree: "declined"}
    conn = await asyncpg.connect(database_urls[0].replace("+asyncpg", ""))
    try:
        events = await conn.fetch("SELECT payload FROM outbox WHERE key=$1", created["id"])
        decisions = [json.loads(e["payload"])["data"] for e in events if b"consent.decline" in e["payload"]]
        assert [e["details"] for e in decisions] == [{"decline_check_ids": [degree]}]
    finally:
        await conn.close()
    accepted = {"invite_token": token, "check_ids": [identity]}
    proof = await step_up(client, {"purpose": "consent", **accepted})
    consent = await ok(await client.post("/v1/consents", json=accepted, headers=proof), 201)
    assert consent["check_ids"] == [identity]
    assert (await client.post(f"/v1/candidate-invites/{token}/decline")).status_code == 409
    assert (await client.get(f"/v1/candidate-invites/{token}")).status_code == 200


async def test_inputs_without_consent_are_refused_with_403(
    client: AsyncClient, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD002")
    check_id = created["checks"][0]["id"]
    token = invite_token(platform)
    as_user("usr_leila")
    # signing in is not consent: the person is not linked to the check until they consent
    response = await client.post(f"/v1/checks/{check_id}/inputs", json={"identity": {"national_id": NATIONAL_ID}})
    assert response.status_code in {403, 404}
    proof = await step_up(client, {"purpose": "consent", "invite_token": token, "check_ids": [check_id]})
    consent = await ok(
        await client.post("/v1/consents", json={"invite_token": token, "check_ids": [check_id]}, headers=proof), 201
    )
    # withdraw it, then try to give inputs: consent-required
    revoke = await step_up(client, {"purpose": "consent_revoke", "consent_id": consent["id"]})
    await ok(await client.delete(f"/v1/consents/{consent['id']}", headers=revoke))
    again = await client.post(f"/v1/checks/{check_id}/inputs", json={"identity": {"national_id": NATIONAL_ID}})
    assert again.status_code in {403, 409}


async def test_the_database_refuses_a_job_without_an_active_consent(
    database_urls: tuple[str, str], client: AsyncClient, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD002")
    check_id = created["checks"][0]["id"]
    token = invite_token(platform)
    as_user("usr_leila")
    proof = await step_up(client, {"purpose": "consent", "invite_token": token, "check_ids": [check_id]})
    consent = await ok(
        await client.post("/v1/consents", json={"invite_token": token, "check_ids": [check_id]}, headers=proof), 201
    )
    conn = await asyncpg.connect(database_urls[0].replace("+asyncpg", ""))
    try:
        insert = "INSERT INTO check_jobs (id, tenant_id, check_id, consent_id, attempt, status, not_before, idempotency_key, created_at) VALUES ($1,'org_test',$2,$3,1,'queued',now(),$4,now())"
        await conn.execute(insert, "job_ok", check_id, consent["id"], "k1")  # an active consent: accepted
        await conn.execute("UPDATE check_consents SET revoked_at = now() WHERE id = $1", consent["id"])
        with pytest.raises(asyncpg.exceptions.CheckViolationError, match="consent_required"):
            await conn.execute(insert, "job_bad", check_id, consent["id"], "k2")  # revoked: refused by the trigger
        with pytest.raises(asyncpg.exceptions.CheckViolationError, match="consent_required"):
            await conn.execute(insert, "job_none", check_id, "cns_missing", "k3")  # no consent at all
    finally:
        await conn.close()
