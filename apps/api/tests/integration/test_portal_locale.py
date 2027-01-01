from collections.abc import Callable
from datetime import timedelta
from functools import partial
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from tests.integration.test_reminder_lifecycle import invite, remind
from tik_api import clock
from tik_api.platform.fake import FakePlatform
from tik_api.settings import get_settings

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def links(platform: FakePlatform, route: str, locale: str) -> set[str]:
    base = str(get_settings().portal_url).rstrip("/")
    expected = base + ("/en" if locale == "en" else "") + f"/{route}/"
    urls = {message["body"].split()[-1] for message in platform.messages if f"/{route}/" in message["body"]}
    for url in urls:
        assert url.startswith(expected)
        token = url.removeprefix(expected)
        assert token and "/" not in token
    return urls


@pytest.mark.parametrize("locale", ["en", "fa"])
async def test_request_and_both_reminders_keep_the_candidates_language(
    app: FastAPI, client: AsyncClient, platform: FakePlatform, make_request: Callable[..., Any], locale: str
) -> None:
    created = await make_request(locale=locale)
    assert {msg["channel"] for msg in platform.messages} == {"sms", "email"}
    assert len(links(platform, "c", locale)) == 2
    clock.travel(timedelta(hours=25))
    assert (await remind(app, platform))["candidates"] == 2
    assert len(links(platform, "c", locale)) == 4
    response = await client.post(f"/v1/verification-requests/{created['id']}/remind")
    assert response.status_code == 202
    assert len(links(platform, "c", locale)) == 6


@pytest.mark.parametrize(("which", "route", "count"), [("hr", "e", 1), ("referees", "r", 3)])
@pytest.mark.parametrize("locale", ["en", "fa"])
async def test_employment_and_reference_links_keep_the_language_on_resend(
    app: FastAPI,
    client: AsyncClient,
    platform: FakePlatform,
    make_request: Callable[..., Any],
    as_user: Callable[..., Any],
    which: str,
    route: str,
    count: int,
    locale: str,
) -> None:
    await invite(which, client, platform, partial(make_request, locale=locale), as_user)
    assert len(links(platform, route, locale)) == count
    clock.travel(timedelta(hours=49))
    assert (await remind(app, platform))[which] == count
    assert len(links(platform, route, locale)) == count * 2
