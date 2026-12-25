"""An employer's catalogue holds its own active packages and no other organisation's."""

from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.conftest import key, ok

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

PACKAGES = "/v1/org/packages"
REQUESTS = "/v1/verification-requests"


async def test_private_catalogue_roles_and_archived_check_snapshot(
    client: AsyncClient, as_user: Any, candidate: dict[str, str]
) -> None:
    body = {
        "name_fa": "احراز هویت تحلیلگر",
        "name_en": "Analyst identity",
        "checks": [{"type": "identity"}],
    }
    saved = await ok(await client.post(PACKAGES, headers=key(), json=body), 201)
    custom_id = saved["id"]
    assert saved["custom"]
    public = (await ok(await client.get("/v1/packages")))["items"]
    standards = {p["id"] for p in public}
    assert standards and custom_id not in standards

    order = {"package_id": custom_id, "purpose": "pre_employment", "candidate": candidate}
    for user in ("usr_manager", "usr_viewer"):
        as_user(user)
        catalogue = (await ok(await client.get(PACKAGES)))["items"]
        assert {p["id"] for p in catalogue} == standards | {custom_id}
        assert (await client.post(REQUESTS, headers=key(), json=order)).status_code == 403
        assert (await client.delete(f"{PACKAGES}/{custom_id}")).status_code == 403

    as_user("usr_other")
    other = {"X-Resana-Org": "org_other"}
    catalogue = (await ok(await client.get(PACKAGES, headers=other)))["items"]
    assert {p["id"] for p in catalogue} == standards
    assert (await client.post(REQUESTS, headers=other | key(), json=order)).status_code == 404

    as_user("usr_recruiter")
    request = await ok(await client.post(REQUESTS, headers=key(), json=order), 201)
    assert request["package_id"] == custom_id
    as_user("usr_admin")
    assert (await client.delete(f"{PACKAGES}/{custom_id}")).status_code == 204
    as_user("usr_recruiter")
    catalogue = (await ok(await client.get(PACKAGES)))["items"]
    assert {p["id"] for p in catalogue} == standards
    assert (await client.post(REQUESTS, headers=key(), json=order)).status_code == 404
    before_archive = await ok(await client.get(f"{REQUESTS}/{request['id']}"))
    assert before_archive["package_id"] == custom_id
    assert [c["type"] for c in before_archive["checks"]] == ["identity"]
