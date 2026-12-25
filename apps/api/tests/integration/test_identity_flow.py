"""A person verifies their identity for their wallet, end to end through the real worker: national
code check, provider match and inquiry (sandbox), credential, share, revoke, and no personal data left."""

from datetime import timedelta

import pytest
from httpx import AsyncClient

from tests.integration.conftest import NATIONAL_ID, key, ok, step_up
from tests.integration.worker import build, drain
from tik_api import clock
from tik_api.pii_scan import scan_database
from tik_api.platform.fake import DEV_OTP_CODE, FakePlatform
from tik_common.vc import sdjwt

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def start_identity(client: AsyncClient, **extra: str) -> dict:  # type: ignore[type-arg]
    return await ok(
        await client.post(
            "/v1/identity-checks", json={"national_id": NATIONAL_ID, "accepted_consent": True, **extra}, headers=key()
        ),
        201,
    )


async def confirm(client: AsyncClient, started: dict) -> dict:  # type: ignore[type-arg]
    return await ok(
        await client.post(
            f"/v1/identity-checks/{started['id']}/otp/confirm",
            json={"challenge_id": started["challenge"]["challenge_id"], "code": DEV_OTP_CODE},
        )
    )


async def test_invalid_national_code_never_reaches_a_provider(
    client: AsyncClient, as_user, platform: FakePlatform
) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_leila")
    response = await client.post("/v1/identity-checks", json={"national_id": "1234567890", "accepted_consent": True})
    assert response.status_code == 422 and response.json()["code"] == "invalid_national_id"
    assert platform.called("send_otp") == []  # nothing was sent and no provider was called


async def test_identity_end_to_end_with_the_sandbox_and_no_pii_left(
    client: AsyncClient, app, as_user, platform: FakePlatform, database_urls
) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_leila")
    started = await start_identity(client)
    assert started["next"] == "otp" and started["challenge"]["destination_masked"].endswith("4567")
    assert started["status"] == "awaiting_input" and started["type"] == "identity"
    queued = await confirm(client, started)
    assert queued["next"] == "queued"
    runner, _, _ = build(app)
    assert await drain(runner) == 1
    status = await ok(await client.get(f"/v1/identity-checks/{started['id']}"))
    assert status["status"] == "completed" and status["result"] == "verified"
    assert status["assurance_level"] == "source_verified" and status["method"] == "provider_match"
    assert status["environment"] == "sandbox" and "sandbox" in status["source"]  # never presented as a real registry
    assert status["explanation"]["fa"].startswith("نتیجه‌ی محیط آزمایشی")
    wallet = await ok(await client.get("/v1/me/credentials"))
    credential = wallet["items"][0]
    assert (
        credential["type"] == "identity"
        and credential["environment"] == "sandbox"
        and credential["assurance_level"] == "source_verified"
    )
    detail = await ok(await client.get(f"/v1/me/credentials/{credential['id']}"))
    assert detail["claims"]["national_id_verified"] is True and "national_id" not in detail["claims"]
    assert detail["claims"]["name_fa"] == "لیلا رضایی" and detail["claims"]["name_en"] in {
        "Leila Rezaei",
        "Laila Rezaei",
        "Leyla Rezaei",
    }
    # no plaintext national code, mobile or card number anywhere: database, outbox events
    import asyncpg

    from tik_api.db import system_session

    async with system_session(app.state.sessionmaker) as session:
        assert await scan_database(session) == []
    conn = await asyncpg.connect(database_urls[0].replace("+asyncpg", ""))
    try:
        payloads = b" ".join(r["payload"] for r in await conn.fetch("SELECT payload FROM outbox"))
        assert (
            NATIONAL_ID.encode() not in payloads and b"09121234567" not in payloads and b"+989121234567" not in payloads
        )
        topics = {r["topic"] for r in await conn.fetch("SELECT topic FROM outbox")}
        assert {"tik.check", "tik.credential", "tik.request"} <= topics
        claim_rows = await conn.fetch(
            "SELECT field, claimed_value_enc FROM claims WHERE field IN ('national_id', 'mobile')"
        )
        assert claim_rows and all(r["claimed_value_enc"] is None for r in claim_rows)  # purged when the check ended
    finally:
        await conn.close()


async def test_mobile_in_another_name_is_neutral_and_offers_the_fallback(
    client: AsyncClient, app, as_user, platform: FakePlatform
) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_leila")
    started = await start_identity(client, mobile="09120000000")
    await confirm(client, started)
    runner, _, _ = build(app)
    await drain(runner)
    status = await ok(await client.get(f"/v1/identity-checks/{started['id']}"))
    assert status["result"] == "unable_to_verify" and status["reason_code"] == "mobile_mismatch"  # not a negative
    assert status["fallback_offered"] is True
    assert (await ok(await client.get("/v1/me/credentials")))["items"] == []
    files = {}
    for kind in ("id_card_front", "id_card_back"):
        uploaded = await ok(
            await client.post(
                "/v1/uploads",
                data={"kind": kind},
                files={"file": ("card.png", b"\x89PNG\r\n\x1a\n" + b"0" * 64, "image/png")},
            ),
            201,
        )
        files[kind] = uploaded["file_id"]
    fallback = await ok(
        await client.post(
            f"/v1/identity-checks/{started['id']}/fallback",
            json={
                "national_id": NATIONAL_ID,
                "accepted_consent": True,
                "card_front_file_id": files["id_card_front"],
                "card_back_file_id": files["id_card_back"],
            },
        ),
        201,
    )
    assert fallback["status"] == "manual_review" and fallback["next"] == "manual_review"


async def test_attempt_cap_is_three_in_24_hours(client: AsyncClient, as_user) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_leila")
    for _ in range(3):
        await start_identity(client)
    again = await client.post("/v1/identity-checks", json={"national_id": NATIONAL_ID, "accepted_consent": True})
    assert again.status_code == 429 and again.json()["code"] == "identity_attempts_exceeded"


async def test_all_providers_down_waits_honestly_and_never_guesses(
    client: AsyncClient, app, as_user, platform: FakePlatform
) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_leila")
    started = await start_identity(client, mobile="09129999999")  # the sandbox provider times out
    await confirm(client, started)
    runner, _, _ = build(app)
    await drain(runner)
    status = await ok(await client.get(f"/v1/identity-checks/{started['id']}"))
    assert status["status"] == "awaiting_provider" and status["result"] is None  # nothing invented
    assert (await ok(await client.get("/v1/me/credentials")))["items"] == []


async def test_share_needs_step_up_hides_what_is_not_chosen_and_revoke_is_immediate(
    client: AsyncClient, app, as_user, platform: FakePlatform
) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_leila")
    started = await start_identity(client)
    await confirm(client, started)
    runner, _, _ = build(app)
    await drain(runner)
    credential = (await ok(await client.get("/v1/me/credentials")))["items"][0]
    body = {
        "credential_ids": [credential["id"]],
        "disclosed_fields": {credential["id"]: ["name_fa", "national_id_verified"]},
        "audience": {"type": "link"},
        "expires_in_days": 30,
    }
    refused = await client.post("/v1/shares", json=body)
    assert refused.status_code == 401 and refused.json()["code"] == "step_up_required"
    for forbidden in ("national_id", "birth_date", "photo"):
        bad = await client.post("/v1/shares", json={**body, "disclosed_fields": {credential["id"]: [forbidden]}})
        assert bad.status_code == 422 and bad.json()["code"] == "field_not_disclosable"
    proof = await step_up(client, {"purpose": "share", "share": body})
    share = await ok(await client.post("/v1/shares", json=body, headers=proof), 201)
    assert (
        share["status"] == "active"
        and share["url"].endswith(f"/v/{share['id']}")
        and share["disclosed_field_count"] == 2
    )
    # the same code cannot create a different share
    other = await client.post("/v1/shares", json={**body, "expires_in_days": 90}, headers=proof)
    assert other.status_code == 401
    # a verifier: no sign-in, only the disclosed claims, signature and status checked
    as_user("usr_nima")
    shown = await ok(await client.get(f"/v1/shares/{share['id']}/presentation", headers={"X-Resana-Org": ""}))
    item = shown["credentials"][0]
    assert (
        item["claims"] == {"name_fa": "لیلا رضایی", "national_id_verified": True}
        and item["checks"]["signature"] is True
    )
    assert shown["sandbox"] is True and shown["issuer"]["did"] == "did:web:tik.test"
    # an independent verifier (no Tik code): the SD-JWT is verified with the published key alone
    did = (await client.get("/.well-known/did.json")).json()
    assert did["id"] == "did:web:tik.test" and did["assertionMethod"]
    from tik_common.vc import jose

    keys = {m["publicKeyJwk"]["kid"]: jose.public_key_from_jwk(m["publicKeyJwk"]) for m in did["verificationMethod"]}
    verified = sdjwt.verify(item["sd_jwt"], keys)
    assert (
        verified.claims["name_fa"] == "لیلا رضایی"
        and "name_en" not in verified.claims
        and "nationality" not in verified.claims
    )
    check = await ok(await client.post("/v1/credentials/verify", json={"sd_jwt": item["sd_jwt"]}))
    assert (
        check["signature"]["valid"]
        and check["status"] == {"revocation": "valid", "suspension": "valid"}
        and check["ok"]
    )
    assert check["disclosed_claims"] == {"name_fa": "لیلا رضایی", "national_id_verified": True}
    # revoke: the link answers 410 at once and the owner sees the views
    as_user("usr_leila")
    assert (await client.delete(f"/v1/shares/{share['id']}")).status_code == 204
    assert (await client.delete(f"/v1/shares/{share['id']}")).status_code == 204  # idempotent
    gone = await client.get(f"/v1/shares/{share['id']}/presentation")
    assert gone.status_code == 410 and gone.json()["code"] == "share_unavailable"
    views = await ok(await client.get(f"/v1/shares/{share['id']}/views"))
    assert views["view_count"] == 1 and set(views["items"][0]) == {
        "viewed_at",
        "viewer_kind",
        "org_id",
    }  # kind and time, never an address


async def test_expired_share_hides_disclosures_even_for_the_same_viewer(client: AsyncClient, app, as_user) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_leila")
    await confirm(client, await start_identity(client))
    runner, _, _ = build(app)
    await drain(runner)
    credential = (await ok(await client.get("/v1/me/credentials")))["items"][0]
    body = {
        "credential_ids": [credential["id"]],
        "disclosed_fields": {credential["id"]: ["name_fa"]},
        "audience": {"type": "link"},
        "expires_in_days": 7,
    }
    proof = await step_up(client, {"purpose": "share", "share": body})
    share = await ok(await client.post("/v1/shares", json=body, headers=proof), 201)
    path = f"/v1/shares/{share['id']}/presentation"
    as_user("usr_nima")
    live = await client.get(path, headers={"X-Resana-Org": ""})
    assert live.headers["Cache-Control"] == "private, no-store"
    assert "Authorization" in live.headers["Vary"] and "X-Resana-Org" in live.headers["Vary"]
    shown = await ok(live)
    assert shown["credentials"][0]["claims"] == {"name_fa": "لیلا رضایی"}
    clock.travel(timedelta(days=7, seconds=1))
    expired = await client.get(path, headers={"X-Resana-Org": ""})
    assert expired.status_code == 410
    assert expired.headers["Cache-Control"] == "private, no-store"
    assert expired.json()["code"] == "share_unavailable"
    for private in ("لیلا", credential["id"], "credentials", "sd_jwt", "name_fa", NATIONAL_ID):
        assert private not in str(expired.json())
    as_user("usr_leila")
    assert (await ok(await client.get(f"/v1/shares/{share['id']}/views")))["view_count"] == 1


async def test_deleting_a_credential_revokes_it_in_the_status_list_and_ends_its_shares(
    client: AsyncClient, app, as_user, platform: FakePlatform
) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_leila")
    started = await start_identity(client)
    await confirm(client, started)
    runner, _, _ = build(app)
    await drain(runner)
    credential = (await ok(await client.get("/v1/me/credentials")))["items"][0]
    body = {"credential_ids": [credential["id"]], "audience": {"type": "link"}, "expires_in_days": 7}
    proof = await step_up(client, {"purpose": "share", "share": body})
    share = await ok(await client.post("/v1/shares", json=body, headers=proof), 201)
    presentation = (await ok(await client.get(f"/v1/shares/{share['id']}/presentation")))["credentials"][0]["sd_jwt"]
    assert (await client.delete(f"/v1/me/credentials/{credential['id']}")).status_code == 204
    assert (await client.get(f"/v1/shares/{share['id']}/presentation")).status_code == 410
    result = await ok(await client.post("/v1/credentials/verify", json={"sd_jwt": presentation}))
    assert (
        result["status"]["revocation"] == "set" and result["ok"] is False
    )  # an independent verifier sees the revocation
    listed = await ok(await client.get("/v1/me/credentials", params={"include_expired": "true"}))
    assert all(i["status"] == "revoked" for i in listed["items"])
