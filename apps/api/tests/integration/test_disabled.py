"""An unlicensed installation still has a wallet but must not collect new checks."""

import base64
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic import SecretStr

from tests.conftest import INTERNAL
from tests.integration.conftest import NATIONAL_ID, key
from tik_api import clock
from tik_api.services.issuer import load_issuer
from tik_api.settings import get_settings
from tik_common.vc import jose

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_disabled_keeps_wallet_and_blocks_invitations(
    client: AsyncClient, as_user: Any, platform: Any, candidate: dict[str, str]
) -> None:
    settings = get_settings()
    settings.allow_sandbox_providers = False
    settings.verification_enabled = False
    assert (await client.get("/readyz")).status_code == 200
    assert (await client.get("/verification-availability")).json() == {"checks": []}
    as_user("usr_recruiter")
    body = {"purpose": "onboarding", "candidate": candidate, "package_id": "pkg_01J9STD002"}
    denied = await client.post("/v1/verification-requests", headers=key(), json=body)
    assert denied.status_code == 503 and denied.json()["code"] == "provider_unavailable"
    assert (await client.get("/v1/verification-requests")).json()["items"] == []
    as_user("usr_leila")
    identity = {"national_id": NATIONAL_ID, "accepted_consent": True}
    denied = await client.post("/v1/identity-checks", json=identity, headers=key())
    assert denied.status_code == 503
    assert (await client.get("/v1/me/credentials")).status_code == 200
    assert (await client.get("/.well-known/did.json")).status_code == 200
    assert not platform.messages and not platform.usage and not platform.called("send_otp")


async def test_worker_capabilities_expire_and_identity_requires_both_kinds(client: AsyncClient) -> None:
    settings = get_settings()
    settings.allow_sandbox_providers = False
    settings.verification_enabled = True
    assert (await client.get("/verification-availability")).json() == {"checks": []}
    body = {"worker_id": "example", "kinds": ["identity"], "adapters": {"match": "identity_match"}}
    route = "/internal/v1/check-jobs/claim"
    assert (await client.post(route, json=body)).status_code == 401
    assert (await client.post(route, json=body, headers=INTERNAL)).status_code == 204
    assert "identity" not in (await client.get("/verification-availability")).json()["checks"]
    body["adapters"] = {"match": "identity_match", "inquire": "identity_inquiry"}
    assert (await client.post(route, json=body, headers=INTERNAL)).status_code == 204
    active = (await client.get("/verification-availability")).json()["checks"]
    assert "identity" in active and "degree" not in active
    clock.travel(timedelta(minutes=3))
    assert (await client.get("/verification-availability")).json() == {"checks": []}


async def test_single_line_issuer_key() -> None:
    settings = get_settings().model_copy()
    pem = jose.generate_private_pem()
    settings.issuer_key_pem = SecretStr(pem)
    expected = load_issuer(settings).key.public_key().public_numbers()
    for encoded in [base64.b64encode(pem.encode()).decode(), pem.replace("\n", "\\n")]:
        settings.issuer_key_pem = SecretStr(encoded)
        assert load_issuer(settings).key.public_key().public_numbers() == expected
    settings.issuer_key_pem = SecretStr("invalid-key-value")
    with pytest.raises(RuntimeError) as err:
        load_issuer(settings)
    assert "invalid-key-value" not in str(err.value)
