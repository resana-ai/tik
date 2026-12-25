"""Core's preloaded registry and Tik's versioned prompts have independent lifecycles."""

import json

import httpx
import pytest
from pydantic import AnyHttpUrl

from tik_api.core_registration import register
from tik_api.settings import Settings


@pytest.mark.anyio
@pytest.mark.parametrize("announce", [False, True])
async def test_register_prompts_when_core_preloads_the_product(announce: bool) -> None:
    paths: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "test"})
        assert request.method == "PUT"
        assert request.headers["Authorization"] == "Bearer test"
        paths.append(request.url.path)
        if "/ai/prompts/" in request.url.path:
            assert json.loads(request.content)["output_schema"]["type"] == "object"
        return httpx.Response(200, json={"version": 1})

    settings = Settings(
        platform_mode="http",
        platform_api_url=AnyHttpUrl("http://core/platform/v1"),
        platform_token_url=AnyHttpUrl("http://core/token"),
        core_register=announce,
    )
    await register(settings, http=httpx.AsyncClient(transport=httpx.MockTransport(reply)))
    expected = {
        f"/platform/v1/ai/prompts/prompts/tik/{name}"
        for name in ("match-employer-name", "redact-sensitive", "explain-discrepancy", "summarize-references")
    }
    if announce:
        expected.add("/platform/v1/products/tik")
    assert set(paths) == expected and len(paths) == len(expected)
