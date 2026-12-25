"""Verify Tik's part of the Core grant write and retry contract."""

import json

import httpx
import pytest
from pydantic import AnyHttpUrl

from tik_api.errors import Problem
from tik_api.platform.http import HttpPlatform
from tik_api.settings import Settings


@pytest.mark.anyio
@pytest.mark.parametrize("receipt", [{"grant_id": "grt_cedar"}, {"id": "grt_cedar"}, {}, {"id": None}, {"id": ""}])
async def test_grant_receipt_and_lost_response(receipt: dict[str, str | None]) -> None:
    seen: list[httpx.Request] = []

    def core(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "private-test"})
        assert request.method == "POST" and request.url.path == "/platform/v1/grants"
        seen.append(request)
        if len(seen) == 1:
            raise httpx.ReadError("Interrupted")
        return httpx.Response(201, json=receipt)

    settings = Settings(
        platform_api_url=AnyHttpUrl("http://core/platform/v1"),
        platform_token_url=AnyHttpUrl("http://core/token"),
    )
    platform = HttpPlatform(settings, transport=httpx.MockTransport(core))
    try:
        grant = platform.create_grant(
            user_id="usr_casey",
            org_id="org_cedar",
            purpose="tik.verification",
            resource="org:org_cedar",
            scope=["employment"],
            idempotency_key="tik-consent:cns_first",
        )
        if "grt_cedar" in receipt.values():
            assert await grant == "grt_cedar"
        else:
            with pytest.raises(Problem):
                await grant
    finally:
        await platform._http.aclose()
    assert len(seen) == 2
    assert seen[0].content == seen[1].content
    assert json.loads(seen[0].content)["scope"] == ["employment"]
    for attempt in seen:
        assert attempt.headers["Idempotency-Key"] == "tik-consent:cns_first"
        assert attempt.headers["X-Resana-Org"] == "org_cedar"
