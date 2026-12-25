"""Core lets an approved action through only when it sees the content the person approved."""

import json

import httpx
import pytest
from pydantic import AnyHttpUrl

from tik_api.platform.http import HttpPlatform
from tik_api.settings import Settings


@pytest.mark.anyio
async def test_the_policy_question_carries_the_arguments_and_the_run_the_approval_neither_adds_nor_drops() -> None:
    sent: dict[str, dict[str, object]] = {}

    def core(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "test-service"})
        sent[request.url.path.rsplit("/", 1)[-1]] = json.loads(request.content)
        return httpx.Response(200, json={"decision": "approval", "id": "apr_1"})

    settings = Settings(
        platform_api_url=AnyHttpUrl("http://core/platform/v1"),
        platform_token_url=AnyHttpUrl("http://core/token"),
    )
    platform = HttpPlatform(settings, transport=httpx.MockTransport(core))
    asked = {"candidate": {"name": "x"}, "channel": "email"}
    who = {"agent": "a", "on_behalf_of": "user:usr_1", "action": "tik.request_verification", "org_id": "org_1"}
    try:
        assert await platform.policy_check(**who, run_id="run_1", arguments=asked) == "approval"
        assert await platform.request_approval(**who, summary="words", payload=asked) == "apr_1"
    finally:
        await platform._http.aclose()
    assert sent["check"]["arguments"] == asked and sent["check"]["run_id"] == "run_1"
    assert "payload" not in sent["check"]
    assert sent["approvals"]["payload"] == asked and sent["approvals"]["summary"] == "words"
    assert "run_id" not in sent["approvals"]  # with one, Core leaves no pass after the yes
