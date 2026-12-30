"""An employer's catalogue holds its own active packages and no other organisation's."""

from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.conftest import key, ok
from tik_api.services import providers

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

PACKAGES = "/v1/org/packages"
REQUESTS = "/v1/verification-requests"
SETTINGS = "/v1/org/settings"


async def test_unavailable_check_cannot_become_the_default(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def active(*_: Any) -> set[str]:
        return {"identity"}

    body = {"name_fa": "مدرک", "name_en": "Degree", "checks": [{"type": "degree"}]}
    custom = (await ok(await client.post(PACKAGES, headers=key(), json=body), 201))["id"]
    before = await client.get(SETTINGS)
    monkeypatch.setattr(providers, "available_checks", active)
    result = await client.patch(
        SETTINGS, headers={"If-Match": before.headers["etag"]}, json={"default_package_id": custom}
    )
    assert result.status_code == 503
    after = await client.get(SETTINGS)
    assert after.headers["etag"] == before.headers["etag"]
    assert (await ok(after))["default_package_id"] is None


async def test_active_default_is_the_first_available_choice_only_for_that_workplace(
    client: AsyncClient, as_user: Any
) -> None:
    body = {"name_fa": "مهندسی", "name_en": "Engineering", "checks": [{"type": "degree"}]}
    custom = (await ok(await client.post(PACKAGES, headers=key(), json=body), 201))["id"]
    current = await client.get(SETTINGS)
    original = current.headers["etag"]
    assert (await ok(current))["default_package_id"] is None

    async def save(tag: str, value: str | None) -> str:
        result = await client.patch(SETTINGS, headers={"If-Match": tag}, json={"default_package_id": value})
        assert (await ok(result))["default_package_id"] == value
        return result.headers["etag"]

    standard = (await ok(await client.get("/v1/packages")))["items"][0]["id"]
    tag = await save(original, standard)
    assert (await ok(await client.get(PACKAGES)))["items"][0]["id"] == standard
    tag = await save(tag, custom)
    patch = await client.patch(SETTINGS, headers={"If-Match": tag}, json={"candidate_notice_days": 8})
    assert (await ok(patch))["default_package_id"] == custom
    tag = patch.headers["etag"]
    stale = await client.patch(SETTINGS, headers={"If-Match": original}, json={"default_package_id": None})
    assert stale.status_code == 412

    as_user("usr_recruiter")
    assert (await ok(await client.get(PACKAGES)))["items"][0]["id"] == custom
    assert (await client.get(SETTINGS)).status_code == 403
    as_user("usr_other")
    other = {"X-Resana-Org": "org_other"}
    config = await client.get(SETTINGS, headers=other)
    assert (await ok(config))["default_package_id"] is None
    attempt = await client.patch(
        SETTINGS, headers={**other, "If-Match": config.headers["etag"]}, json={"default_package_id": custom}
    )
    assert attempt.status_code == 404
    as_user("usr_admin")
    tag = await save(tag, None)
    tag = await save(tag, custom)
    assert (await client.delete(f"{PACKAGES}/{custom}")).status_code == 204
    cleared = await client.get(SETTINGS)
    assert (await ok(cleared))["default_package_id"] is None
    assert cleared.headers["etag"] != tag
    for missing in (custom, "pkg_no_such_package"):
        result = await client.patch(
            SETTINGS, headers={"If-Match": cleared.headers["etag"]}, json={"default_package_id": missing}
        )
        assert result.status_code == 404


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
