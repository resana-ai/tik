"""Role changes invalidate the next read or write, including old tab submissions."""

from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.conftest import key, ok
from tik_api.platform.fake import FakePlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_removed_recruiter_cannot_reopen_or_change_a_request(
    client: AsyncClient, as_user: Any, candidate: dict[str, str], platform: FakePlatform
) -> None:
    as_user("usr_recruiter")
    url = "/v1/verification-requests"
    draft = {
        "package_id": "pkg_01J9STD002",
        "purpose": "pre_employment",
        "candidate": candidate,
    }
    original_key = key()
    order = await ok(await client.post(url, headers=original_key, json=draft), 201)
    request = f"{url}/{order['id']}"
    before = await ok(await client.get(request))
    assert before["candidate_name"] == candidate["name"]
    messages = len(platform.messages)
    platform.personas["usr_recruiter"].pop("org_test")
    for path in (
        url,
        request,
        request + "/timeline",
        request + "/report",
        request + "/report/versions",
        "/v1/me/request-views",
    ):
        denied = await client.get(path)
        assert denied.status_code == 403
        assert candidate["name"] not in denied.text
        assert candidate["email"] not in denied.text
    for headers in (original_key, key()):
        denied = await client.post(url, headers=headers, json=draft)
        assert denied.status_code == 403
        assert candidate["name"] not in denied.text
    for action in ("/remind", "/cancel"):
        denied = await client.post(request + action, headers=key())
        assert denied.status_code == 403
        assert candidate["email"] not in denied.text
    assert len(platform.messages) == messages
    as_user("usr_admin")
    current = await ok(await client.get(request))
    assert current["status"] == before["status"]
    assert (await ok(await client.get(url)))["total"] == 1
