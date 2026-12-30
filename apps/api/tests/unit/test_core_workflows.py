"""Core HTTP contracts. All responses including transient errors stay in memory."""

import json
from datetime import date
from typing import Any

import httpx
import pytest
from pydantic import AnyHttpUrl

from tik_api.errors import Problem
from tik_api.platform.http import HttpPlatform
from tik_api.platform.models import Notification, Recipient
from tik_api.settings import Settings
from tik_checks.core import Core, CoreUnavailable
from tik_checks.settings import Settings as WorkerSettings

pytestmark = pytest.mark.anyio


class Exchange:
    def __init__(self, *replies: Any):
        self.replies = list(replies)
        self.tokens = 0
        self.requests: list[httpx.Request] = []
        self.transport = httpx.MockTransport(self.respond)

    def respond(self, r: httpx.Request) -> httpx.Response:
        assert r.url.host == "core.invalid"
        if r.url.path == "/token":
            self.tokens += 1
            return httpx.Response(200, json={"access_token": "in-memory"})
        assert r.headers["authorization"] == "Bearer in-memory"
        self.requests.append(r)
        response = self.replies.pop(0)
        if isinstance(response, Exception):
            raise response
        if isinstance(response, int):
            return httpx.Response(response)
        return httpx.Response(200, json=response)

    def body(self, index: int = -1) -> dict[str, Any]:
        return json.loads(self.requests[index].content)

    def platform(self) -> HttpPlatform:
        return HttpPlatform(
            Settings(
                platform_api_url=AnyHttpUrl("https://core.invalid"),
                platform_token_url=AnyHttpUrl("https://core.invalid/token"),
                authz_cache_seconds=120,
            ),
            self.transport,
        )

    def checks(self) -> Core:
        return Core(
            WorkerSettings(
                platform_api_url=AnyHttpUrl("https://core.invalid"),
                platform_token_url=AnyHttpUrl("https://core.invalid/token"),
            ),
            self.transport,
        )


async def test_membership_changes_refresh_only_the_affected_cache_entry():
    x = Exchange({"allowed": False}, {"allowed": True}, 204, {"allowed": True}, 204, {"allowed": False})
    core = x.platform()
    relation = {"subject": "user:u1", "relation": "member", "object": "org:alpha"}
    second = {**relation, "object": "org:beta"}
    try:
        assert not await core.authz_check(**relation)
        assert await core.authz_check(**second)
        assert not await core.authz_check(**relation)
        await core.authz_write(**relation)
        assert await core.authz_check(**relation)
        await core.authz_delete(**relation)
        assert not await core.authz_check(**relation)
        assert await core.authz_check(**second)
    finally:
        await core.aclose()
    assert x.tokens == 1
    assert [r.headers["x-resana-org"] for r in x.requests if r.url.path == "/authz/check"] == [
        "alpha",
        "beta",
        "alpha",
        "alpha",
    ]
    assert x.body(2) == x.body(4) == relation


async def test_graceful_retry_and_missing_org():
    x = Exchange(
        503,
        httpx.ConnectError("offline"),
        {"name": "North", "company_verified": True},
        {"items": [{"user_id": "u1", "role": "owner", "name": "Sam"}]},
        404,
    )
    core = x.platform()
    try:
        assert (await core.org_profile("alpha"))["verified"]
        assert [m.name for m in await core.org_members("alpha")] == ["Sam"]
        with pytest.raises(Problem) as exc:
            await core.org_profile("beta")
        assert exc.value.status == 404
        assert [r.url.path for r in x.requests] == ["/orgs/alpha"] * 3 + ["/orgs/alpha/members", "/orgs/beta"]
    finally:
        await core.aclose()


async def test_verification_challenge_respects_destination_locale_and_single_attempt():
    x = Exchange(
        {"otp_id": "otp1", "destination_masked": "a***", "expires_at": "2030-01-01T00:00:00Z"},
        {"verified": False},
        {"verified": True, "step_up_token": "confirmed"},
        503,
    )
    core = x.platform()
    try:
        challenge = await core.send_otp(
            destination="a@example.invalid", purpose="consent", bind_hash="request-1", locale="en"
        )
        assert challenge.id == "otp1" and x.body()["locale"] == "en"
        assert await core.verify_otp(otp_id=challenge.id, code="000000") is None
        assert await core.verify_otp(otp_id=challenge.id, code="000001") == "confirmed"
        with pytest.raises(Problem) as exc:
            await core.verify_otp(otp_id=challenge.id, code="000002")
        assert exc.value.status == 503 and len(x.requests) == 4
    finally:
        await core.aclose()


async def test_message_retries_preserve_receipts_and_do_not_retain_the_contact():
    x = Exchange({"id": "n1"}, {"id": "n2"}, 503, {"message_id": "m1"}, 503)
    core = x.platform()
    try:
        for i, recipient in enumerate(
            (Recipient(user_id="user1"), Recipient(email="team@example.invalid", locale="en")), start=1
        ):
            n = Notification(
                recipient=recipient, kind="tik.report_ready", title={"en": "Ready"}, idempotency_key=f"notice-{i}"
            )
            assert await core.notify(n) == f"n{i}"
        assert x.body(0)["user_ids"] == ["user1"] and "recipient" not in x.body(0)
        assert x.body(1)["recipient"] == {"email": "team@example.invalid", "locale": "en"} and "user_ids" not in x.body(
            1
        )
        req = {"channel": "email", "to": "team@example.invalid", "body": "Ready"}
        assert await core.send_message(**req, idempotency_key="notice-3") == "m1"
        assert x.body(2) == x.body(3)
        assert x.body()["transactional"] and not x.body()["retain_recipient"]
        assert [r.headers["idempotency-key"] for r in x.requests] == ["notice-1", "notice-2", "notice-3", "notice-3"]
        with pytest.raises(Problem):
            await core.send_message(**req)
        assert len(x.requests) == 5
    finally:
        await core.aclose()


async def test_document_evidence_and_usage_stay_bound_to_the_org():
    x = Exchange(
        {"status": "parsed", "pages": ["degree"], "language": "en"},
        {"status": "parsed", "pages": [" "]},
        409,
        {"file_id": "saved"},
        {"plan": "standard", "limits": {"identity": None}},
        204,
    )
    core = x.platform()
    try:
        parsed = await core.parse_document(file_id="input", kind="education", retain=False)
        assert parsed.status == "parsed" and parsed.language == "en" and not x.body()["retain"]
        for _ in range(2):
            assert (await core.parse_document(file_id="input", kind="education")).status == "failed"
        doc = await core.render_document(title="Report", html="<p>Verified</p>", org_id="alpha", idempotency_key="once")
        assert doc.file_id == "saved" and x.body()["format"] == "pdf"
        assert x.requests[-1].headers["x-resana-org"] == "alpha"
        assert (await core.entitlements("alpha")).limit("identity") == -1
        await core.report_usage(unit="identity", quantity=1, org_id="alpha", idempotency_key="usage")
        assert x.body() == {"unit": "identity", "quantity": 1, "org_id": "alpha"}
        assert x.requests[-1].headers["idempotency-key"] == "usage"
    finally:
        await core.aclose()


async def test_prompt_fallback_and_reference_dates():
    x = Exchange(
        {"output": {"language": "en"}},
        {"output": "invalid"},
        500,
        {"items": [{"date": "2026-12-30"}, {"gregorian": "2026-12-31T01:00:00"}, {"date": "missing"}]},
        400,
    )
    core = x.platform()
    try:
        for expected in ({"language": "en"}, None, None):
            assert await core.run_prompt(prompt_id="test", payload={}, org_id="alpha", locale="en") == expected
            assert x.requests[-1].headers["x-resana-org"] == "alpha"
        assert await core.holidays(year=2026) == [date(2026, 12, 30), date(2026, 12, 31)]
        assert await core.holidays(year=2027) == []
    finally:
        await core.aclose()


async def test_hooks_are_managed_for_the_selected_workspace():
    x = Exchange({"items": [{"id": "wh"}]}, {"id": "wh2"}, {"ok": True}, 204)
    core = x.platform()
    try:
        assert await core.webhooks("alpha") == [{"id": "wh"}]
        assert (await core.create_webhook(org_id="alpha", url="https://hook.invalid", events=["ready"]))["id"] == "wh2"
        assert x.body()["org_id"] == "alpha"
        assert (await core.test_webhook(org_id="alpha", webhook_id="wh2"))["ok"]
        assert x.requests[-1].url.path == "/webhooks/wh2/test"
        await core.delete_webhook(org_id="alpha", webhook_id="wh")
        assert x.requests[-1].url.params["org_id"] == "alpha"
    finally:
        await core.aclose()


async def test_checks_distinguish_retryable_parse_from_manual_review():
    x = Exchange(
        {"status": "parsed", "pages": ["One", "Two"]},
        409,
        503,
        httpx.ReadTimeout("offline"),
        422,
        {"status": "parsed", "pages": [" "]},
        {"status": "failed", "pages": ["partial"]},
    )
    checks = x.checks()
    try:
        assert await checks.parse("file") == ["One", "Two"]
        assert x.body()["file_id"] == "file"
        for _ in range(3):
            with pytest.raises(CoreUnavailable):
                await checks.parse("file")
        for _ in range(3):
            assert await checks.parse("file") == []
        assert x.tokens == 1
    finally:
        await checks.aclose()


async def test_checks_preserve_prompt_version_without_accepting_invalid_results():
    x = Exchange(
        {"output": {"ok": True}, "prompt_version": "3"}, httpx.ReadError("lost"), 503, {"output": ["unexpected"]}
    )
    checks = x.checks()
    try:
        assert await checks.run_prompt("evaluate", {"input": 1}, org_id="alpha", locale="en") == ({"ok": True}, "3")
        assert x.requests[0].headers["x-resana-org"] == "alpha"
        assert x.body()["locale"] == "en"
        for _ in range(3):
            assert await checks.run_prompt("evaluate", {}) is None
            assert "x-resana-org" not in x.requests[-1].headers
        assert x.tokens == 1
    finally:
        await checks.aclose()
