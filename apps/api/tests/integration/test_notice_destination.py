import re
from collections.abc import Callable
from functools import partial
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from tests.integration.conftest import key, ok
from tests.integration.test_lifecycle import finished_identity_request
from tik_api.platform.fake import FakePlatform
from tik_api.settings import get_settings

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.mark.parametrize(("locale", "prefix"), [("en", "/en"), ("fa", "")])
async def test_notice_messages_open_the_same_answerable_notice(
    client: AsyncClient,
    app: FastAPI,
    platform: FakePlatform,
    make_request: Callable[..., Any],
    as_user: Callable[..., Any],
    locale: str,
    prefix: str,
) -> None:
    request, context = await finished_identity_request(
        client, app, platform, partial(make_request, locale=locale), as_user
    )
    as_user("usr_recruiter")
    path = "/v1/verification-requests/" + request["id"]
    await ok(await client.get(path + "/report"))
    before = len(platform.messages)
    body = {"check_ids": [context["check"]], "response_days": 5}
    headers = key()
    notice = await ok(await client.post(path + "/candidate-notices", json=body, headers=headers), 201)
    assert set(notice) == {"id", "request_id", "check_ids", "status", "sent_at", "response_due_at"}
    assert notice["request_id"] == request["id"] and notice["check_ids"] == [context["check"]]
    assert "usr_leila" not in str(notice)
    replay = await client.post(path + "/candidate-notices", json=body, headers=headers)
    assert await ok(replay, 201) == notice
    assert replay.headers["Idempotent-Replayed"] == "true"
    deliveries = platform.messages[before:]
    assert len(deliveries) == 2
    assert {message["channel"] for message in deliveries} == {"sms", "email"}
    (notification,) = [n for n in platform.notifications if n.kind == "tik.notice"]
    assert notification.recipient.user_id == "usr_leila" and notification.org_id is None
    assert notification.idempotency_key == f"ntc:{notice['id']}"
    link = notification.link
    assert link is not None
    assert all(message["body"].split()[-1] == link for message in deliveries)
    base = str(get_settings().portal_url).rstrip("/") + prefix
    match = re.fullmatch(re.escape(base) + r"/c/[A-Za-z0-9_-]{10,}/notices/([A-Za-z0-9_-]+)", link)
    assert match and match.group(1) == notice["id"]

    as_user("usr_leila")
    mine = await ok(await client.get("/v1/me/requests"))
    own = next(item for item in mine["items"] if item["id"] == request["id"])
    assert [n["id"] for n in own["notices"]] == [notice["id"]]
    endpoint = "/v1/candidate-notices/" + match.group(1)
    opened = await ok(await client.get(endpoint))
    assert opened["request_id"] == request["id"]
    assert opened["status"] == "sent" and not opened["responded"]
    answer = await client.post(endpoint + "/responses", json={"response": "My name has a different spelling."})
    assert answer.status_code == 201
    saved = await ok(await client.get(endpoint))
    assert saved["status"] == "responded" and saved["responded"] is True
    report = await ok(await client.get(f"/v1/me/requests/{saved['request_id']}/report"))
    assert report["candidate_notes"][0]["notice_id"] == notice["id"]


async def test_notice_without_a_linked_account_stays_contact_only(
    client: AsyncClient, platform: FakePlatform, make_request: Callable[..., Any]
) -> None:
    request = await make_request("pkg_01J9STD002")
    before = len(platform.messages)
    notice = await ok(
        await client.post(
            f"/v1/verification-requests/{request['id']}/candidate-notices",
            json={"check_ids": [request["checks"][0]["id"]], "response_days": 5},
            headers=key(),
        ),
        201,
    )
    assert not any(n.kind == "tik.notice" for n in platform.notifications)
    deliveries = platform.messages[before:]
    assert len(deliveries) == 2 and {message["channel"] for message in deliveries} == {"sms", "email"}
    assert all(message["body"].endswith("/notices/" + notice["id"]) for message in deliveries)
