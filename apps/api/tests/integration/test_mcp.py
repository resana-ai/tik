"""The MCP server at /mcp/ over its real transport (Streamable HTTP, JSON), with real RS256 tokens:
the six tools, the authority classes, delegated (exchanged) tokens, ``external_ref`` and what never
leaves the building. Core's gateway is the usual caller; these tests call the way it does."""

import json
import time
import uuid
from collections.abc import AsyncIterator, Callable
from types import SimpleNamespace
from typing import Any

import asyncpg
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from tests.integration.conftest import NATIONAL_ID, key, ok, step_up
from tests.integration.test_employer_flow import consent_all
from tests.integration.test_identity_flow import confirm, start_identity
from tests.integration.worker import build, drain
from tik_api.db import tenant_session
from tik_api.mcp.tools import CATALOG, FIRST
from tik_api.models.core import PERSONAL
from tik_api.models.wallet import Credential
from tik_api.platform.fake import DEV_OTP_CODE, FakePlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ISSUER = "https://id.test/resana"


class Stub:
    def get_signing_key_from_jwt(self, _token: str) -> SimpleNamespace:
        return SimpleNamespace(key=PRIVATE_KEY.public_key())


def mint(
    sub: str,
    scopes: list[str],
    *,
    org: str | None = None,
    agent: str | None = None,
    run: str | None = "run_01",
    audience: str = "tik",
    lifetime: int = 900,
    outside: bool = False,
) -> str:
    """A token as Core mints it: a person's own, or an exchanged one for an agent run (``act``, ``org_id``)."""
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": ISSUER,
        "aud": [audience, "resana"] if audience == "tik" else audience,
        "sub": sub,
        "iat": now,
        "exp": now + lifetime,
        "scope": " ".join(scopes),
        "azp": "resana-core" if agent else "tik-web",
    }
    if agent:
        claims |= {"token_type": "exchanged", "org_id": org, "act": {"sub": "resana-core", "run": run, "agent": agent}}
    if outside:  # an app from outside asked Core for this token
        claims |= {"azp": "app_x", "act": {**claims["act"], "act": {"sub": "agt_app"}}}
    return jwt.encode(claims, PRIVATE_KEY, algorithm="RS256", headers={"kid": "test"})


@pytest.fixture(autouse=True)
def signing_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tik_api.security._jwks", lambda: Stub())


@pytest.fixture
async def mcp(app: Any) -> AsyncIterator[Callable[..., Any]]:
    """call(tool, arguments, token) -> (is_error, structured content or error text)."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:

        async def rpc(method: str, params: dict[str, Any], token: str | None, org: str | None = None) -> dict[str, Any]:
            headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            if org:
                headers["X-Resana-Org"] = org
            response = await http.post(
                "/mcp/",
                json={"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": method, "params": params},
                headers=headers,
            )
            assert response.status_code == 200, response.text
            return response.json()  # type: ignore[no-any-return]

        async def call(
            tool: str, arguments: dict[str, Any], token: str | None, org: str | None = None
        ) -> tuple[bool, Any]:
            body = await rpc("tools/call", {"name": tool, "arguments": arguments}, token, org)
            result = body["result"]
            if result.get("isError"):
                return True, result["content"][0]["text"]
            return False, result.get("structuredContent") or json.loads(result["content"][0]["text"])

        call.rpc = rpc  # type: ignore[attr-defined]
        yield call


RECRUITER_SCOPES = ["tik.requests:write", "tik.reports:read", "tik.packages:read"]
CANDIDATE = {"name": "لیلا رضایی", "mobile": "09121234567"}


async def test_the_server_lists_exactly_the_tools_with_descriptions(mcp: Any) -> None:
    body = await mcp.rpc("tools/list", {}, mint("usr_recruiter", RECRUITER_SCOPES, org="org_test", agent="copilot"))
    tools = {t["name"]: t for t in body["result"]["tools"]}
    assert set(tools) == set(CATALOG) and len(FIRST) == 6
    assert all(
        len(tools[name]["description"]) > 80 for name in FIRST
    )  # an agent reads these; they say what each one does
    assert "external_ref" in json.dumps(tools["request_verification"]["inputSchema"])
    # without this an agent searched for the candidate in vain and never asked (24 December 2026)
    assert "no record in Resana" in tools["request_verification"]["description"]
    # no tool takes or returns a national code, a birth date or a photo
    assert "national_id" not in json.dumps({n: t["inputSchema"] for n, t in tools.items()})


async def test_a_call_needs_a_valid_token_the_scope_and_the_organisation(mcp: Any) -> None:
    refused, text = await mcp("list_verification_packages", {}, None)
    assert refused and "unauthenticated" in text
    refused, text = await mcp("list_verification_packages", {}, "not-a-jwt")
    assert refused and "invalid-token" in text
    expired = mint("usr_recruiter", RECRUITER_SCOPES, lifetime=-60)
    refused, text = await mcp("list_verification_packages", {}, expired, "org_test")
    assert refused and "invalid-token" in text
    wrong_audience = mint("usr_recruiter", RECRUITER_SCOPES, audience="somebody-else")
    refused, text = await mcp("list_verification_packages", {}, wrong_audience, "org_test")
    assert refused and "invalid-token" in text
    refused, text = await mcp(
        "request_verification", {"candidate": CANDIDATE}, mint("usr_recruiter", ["tik.packages:read"]), "org_test"
    )
    assert refused and "insufficient-scope" in text
    # a person of another organisation is not a member of this one
    refused, text = await mcp("list_verification_packages", {}, mint("usr_other", RECRUITER_SCOPES), "org_test")
    assert refused and "forbidden" in text
    # a viewer may read packages but may not ask for a verification
    refused, text = await mcp(
        "request_verification",
        {"candidate": CANDIDATE, "purpose": "onboarding", "package_id": "pkg_01J9STD002"},
        mint("usr_viewer", RECRUITER_SCOPES),
        "org_test",
    )
    assert refused and "forbidden" in text


async def test_packages_come_with_price_and_sla_in_the_callers_language(mcp: Any) -> None:
    ok_, fa = await mcp("list_verification_packages", {}, mint("usr_recruiter", RECRUITER_SCOPES), "org_test")
    assert not ok_ and len(fa["packages"]) >= 4
    cheapest = fa["packages"][0]
    assert (
        cheapest["price"]["currency"] == "IRR"
        and cheapest["price"]["toman"] * 10 == cheapest["price"]["amount"]
        and cheapest["price"]["words"].endswith(" تومان")
        and isinstance(cheapest["price"]["amount"], int)
        and cheapest["sla_days"] >= 1
    )
    _, en = await mcp("list_verification_packages", {"lang": "en"}, mint("usr_recruiter", RECRUITER_SCOPES), "org_test")
    assert {p["id"] for p in en["packages"]} == {p["id"] for p in fa["packages"]}
    assert any(p["name"].isascii() for p in en["packages"]) and not any(p["name"].isascii() for p in fa["packages"])


async def test_request_verification_by_a_person_sends_an_invitation_and_echoes_external_ref(
    mcp: Any, client: AsyncClient, as_user: Any, platform: FakePlatform, database_urls: tuple[str, str]
) -> None:
    token = mint("usr_recruiter", RECRUITER_SCOPES)
    failed, answer = await mcp(
        "request_verification",
        {
            "candidate": CANDIDATE,
            "purpose": "pre_employment",
            "package_id": "pkg_01J9STD002",
            "external_ref": "ats:cand_42",
            "role_title": "کارشناس ریسک",
        },
        token,
        "org_test",
    )
    assert not failed, answer
    assert answer["status"] == "awaiting_consent" and answer["external_ref"] == "ats:cand_42"
    assert answer["price_estimate"]["currency"] == "IRR" and answer["checks"]
    # the candidate got the consent invitation and nothing ran: no check is billed or started without consent
    assert any("/c/" in m["body"] for m in platform.messages)
    assert platform.called("record_usage") == []
    as_user("usr_recruiter")
    listed = await ok(await client.get("/v1/verification-requests", params={"external_ref": "ats:cand_42"}))
    assert [i["id"] for i in listed["items"]] == [answer["request_id"]]
    # the same external reference cannot be requested twice
    again, text = await mcp(
        "request_verification",
        {
            "candidate": CANDIDATE,
            "purpose": "pre_employment",
            "package_id": "pkg_01J9STD002",
            "external_ref": "ats:cand_42",
        },
        token,
        "org_test",
    )
    assert again and "duplicate_external_ref" in text.replace("-", "_")
    conn = await asyncpg.connect(database_urls[0].replace("+asyncpg", ""))
    try:
        events = await conn.fetch("SELECT payload FROM outbox WHERE topic = 'tik.request'")
        audits = await conn.fetch("SELECT payload FROM outbox WHERE topic = 'core.audit.ingest'")
    finally:
        await conn.close()
    assert events and all(b"ats:cand_42" in e["payload"] for e in events)
    # the call is in the audit trail Core chains, by action, with no personal data in its details
    recorded = [json.loads(a["payload"])["data"] for a in audits]
    assert any(a["action"] == "mcp.request_verification" for a in recorded)
    assert CANDIDATE["name"] not in json.dumps(recorded, ensure_ascii=False)


async def test_a_purpose_is_required_and_a_package_or_checks(mcp: Any) -> None:
    token = mint("usr_recruiter", RECRUITER_SCOPES)
    failed, text = await mcp(
        "request_verification", {"candidate": CANDIDATE, "package_id": "pkg_01J9STD002"}, token, "org_test"
    )
    assert failed and "purpose" in text
    failed, text = await mcp(
        "request_verification", {"candidate": CANDIDATE, "purpose": "onboarding"}, token, "org_test"
    )
    assert failed and "package_id or checks" in text


async def test_an_agent_outside_its_autonomy_gets_pending_approval_and_nothing_is_sent(
    mcp: Any, client: AsyncClient, as_user: Any, platform: FakePlatform
) -> None:
    platform.policy = "approval"
    agent_token = mint("usr_recruiter", RECRUITER_SCOPES, org="org_test", agent="hiring-assistant", run="run_7f")
    args = {
        "candidate": CANDIDATE,
        "purpose": "pre_employment",
        "package_id": "pkg_01J9STD002",
        "external_ref": "ats:cand_7",
    }
    failed, answer = await mcp("request_verification", args, agent_token)  # the organisation comes from the token
    assert not failed and answer["status"] == "pending_approval" and answer["approval_id"].startswith("apr_")
    approval = platform.approvals[answer["approval_id"]]
    assert approval["action"] == "tik.request_verification" and approval["org_id"] == "org_test"
    assert "ارسال دعوت" in approval["summary"]  # what the approver reads, in Persian first
    assert CANDIDATE["name"] in approval["summary"] and CANDIDATE["mobile"] not in approval["summary"]  # masked
    assert approval["payload"] == args  # Core compares the approved content with the call itself
    assert platform.policy_calls[-1] == {"action": "tik.request_verification", "run_id": "run_7f", "arguments": args}
    assert platform.messages == []  # no invitation went out
    as_user("usr_recruiter")
    assert (await ok(await client.get("/v1/verification-requests")))["items"] == []
    # approved: the same call goes through, and the run id is in the audit trail
    platform.policy = "allow"
    failed, created = await mcp("request_verification", args, agent_token)
    assert not failed and created["status"] == "awaiting_consent" and created["external_ref"] == "ats:cand_7"
    assert any("/c/" in m["body"] for m in platform.messages)
    assert (
        await mcp(
            "request_verification",
            args,
            mint("usr_recruiter", RECRUITER_SCOPES, org="org_test", agent="hiring-assistant"),
        )
    )[0]
    # denied by the autonomy policy
    platform.policy = "deny"
    failed, text = await mcp("request_verification", {**args, "external_ref": "ats:cand_8"}, agent_token)
    assert failed and "forbidden" in text


async def test_agent_calls_carry_the_run_in_tiks_audit_trail(mcp: Any, database_urls: tuple[str, str]) -> None:
    token = mint("usr_recruiter", RECRUITER_SCOPES, org="org_test", agent="hiring-assistant", run="run_audit_1")
    failed, _ = await mcp("list_verification_packages", {}, token)
    assert not failed
    conn = await asyncpg.connect(database_urls[0].replace("+asyncpg", ""))
    try:
        rows = await conn.fetch("SELECT payload FROM outbox WHERE topic = 'core.audit.ingest'")
    finally:
        await conn.close()
    entry = next(
        d for d in (json.loads(r["payload"])["data"] for r in rows) if d["action"] == "mcp.list_verification_packages"
    )
    assert entry["agent"] == "hiring-assistant" and entry["details"]["run_id"] == "run_audit_1"
    assert entry["details"]["client_id"] == "resana-core"


async def test_report_for_an_organisation_and_for_the_candidate_and_for_nobody_else(
    mcp: Any, client: AsyncClient, app: Any, platform: FakePlatform, make_request: Any, as_user: Any
) -> None:
    created = await make_request("pkg_01J9STD002")
    recruiter = mint("usr_recruiter", RECRUITER_SCOPES)
    failed, early = await mcp("get_verification_report", {"request_id": created["id"]}, recruiter, "org_test")
    assert not failed and early["ready"] is False and early["checks"]  # statuses only before the report exists
    ids = await consent_all(client, platform, as_user)
    check_id = ids["by_type"]["identity"][0]
    inputs = await ok(
        await client.post(
            f"/v1/checks/{check_id}/inputs", json={"identity": {"national_id": NATIONAL_ID, "mobile": "09121234567"}}
        )
    )
    await ok(
        await client.post(
            f"/v1/checks/{check_id}/otp/confirm",
            json={"challenge_id": inputs["challenge"]["challenge_id"], "code": DEV_OTP_CODE},
        )
    )
    runner, _, _ = build(app)
    await drain(runner)
    failed, report = await mcp("get_verification_report", {"request_id": created["id"]}, recruiter, "org_test")
    assert not failed and report["viewer"] == "organization" and report["sections"]
    flat = json.dumps(report, ensure_ascii=False)
    assert (
        NATIONAL_ID not in flat and "09121234567" not in flat and "birth" not in flat.lower()
    )  # never in a tool answer
    assert "score" not in flat.lower() or "no overall score" in flat.lower()  # the decision is a person's
    # the candidate gets their own copy through the same tool, without referee answers
    failed, own = await mcp(
        "get_verification_report", {"request_id": created["id"]}, mint("usr_leila", ["tik.reports:read"])
    )
    assert not failed and own["viewer"] == "candidate"
    # another person, and another organisation, get nothing
    failed, text = await mcp(
        "get_verification_report", {"request_id": created["id"]}, mint("usr_nima", ["tik.reports:read"])
    )
    assert failed and "forbidden" in text
    failed, text = await mcp(
        "get_verification_report", {"request_id": created["id"]}, mint("usr_other", RECRUITER_SCOPES), "org_other"
    )
    assert failed
    # a hiring manager reads it only once it is shared with them, and a viewer never does
    assert (
        await mcp(
            "get_verification_report", {"request_id": created["id"]}, mint("usr_manager", RECRUITER_SCOPES), "org_test"
        )
    )[0]
    assert (
        await mcp(
            "get_verification_report", {"request_id": created["id"]}, mint("usr_viewer", RECRUITER_SCOPES), "org_test"
        )
    )[0]


async def test_wallet_tools_list_share_with_approval_and_revoke(
    mcp: Any, client: AsyncClient, app: Any, as_user: Any, platform: FakePlatform
) -> None:
    as_user("usr_leila")
    started = await start_identity(client)
    await confirm(client, started)
    runner, _, _ = build(app)
    await drain(runner)
    wallet_scopes = ["tik.credentials:read", "tik.shares:write"]
    token = mint("usr_leila", wallet_scopes, agent="copilot", org=None, run="run_w1")
    failed, listing = await mcp("list_my_credentials", {}, token)
    assert not failed and len(listing["items"]) == 1
    credential = listing["items"][0]
    assert credential["type"] == "identity" and credential["environment"] == "sandbox"
    assert "claims" not in credential and NATIONAL_ID not in json.dumps(listing)  # no claim values
    # a wallet with more than a hundred credentials is shown whole
    async with tenant_session(app.state.sessionmaker, PERSONAL) as session:
        first = await session.get(Credential, credential["credential_id"])
        assert first is not None
        same = {c.name: getattr(first, c.name) for c in Credential.__table__.columns}
        session.add_all(
            Credential(**{**same, "id": f"vc_more{n}", "status_list_index": 10_000 + n}) for n in range(105)
        )
    assert len((await mcp("list_my_credentials", {}, token))[1]["items"]) == 106
    async with tenant_session(app.state.sessionmaker, PERSONAL) as session:
        await session.execute(delete(Credential).where(Credential.id.startswith("vc_more")))
    # someone else's wallet is empty for them
    assert (await mcp("list_my_credentials", {}, mint("usr_nima", wallet_scopes)))[1]["items"] == []
    # sharing ALWAYS waits for the person's own one-time code, whatever the autonomy policy says
    platform.policy = "allow"
    failed, pending = await mcp(
        "share_credential",
        {"credential_ids": [credential["credential_id"]], "audience": {"type": "link"}, "expires_in_days": 7},
        token,
    )
    assert not failed and pending["status"] == "pending_approval" and pending["approval_id"].startswith("apr_")
    assert "one-time code" in pending["needs"]
    share_id = pending["share_id"]
    as_user("usr_leila")
    assert (await client.get(f"/v1/shares/{share_id}/presentation")).status_code in {
        404,
        410,
        403,
        409,
    }  # nothing visible yet
    # the person confirms with the code, then an agent may revoke at once (it only reduces access)
    proof = await step_up(client, {"purpose": "share", "share_id": share_id})
    confirmed = await client.post(f"/v1/shares/{share_id}/confirm", headers=proof)
    assert confirmed.status_code in {200, 201}, confirmed.text
    failed, revoked = await mcp("revoke_share", {"share_id": share_id}, token)
    assert not failed and revoked["status"] == "revoked"
    failed, again = await mcp("revoke_share", {"share_id": share_id}, token)
    assert not failed and again["status"] == "revoked"  # safe to repeat
    assert (await client.get(f"/v1/shares/{share_id}/presentation")).status_code == 410
    # a share that is not theirs is not found
    failed, text = await mcp("revoke_share", {"share_id": share_id}, mint("usr_nima", wallet_scopes))
    assert failed and "not-found" in text


async def test_no_tool_written_by_hand_is_critical_and_every_tool_has_a_scope() -> None:
    # a critical action of mcp/actions.py calls nothing: it answers with the page
    assert all(CATALOG[name][0].value in {"read", "write", "outward"} for name in FIRST)
    assert all(
        scope.startswith("tik.") and scope.rsplit(":", 1)[1] in {"read", "write"} for _, scope in CATALOG.values()
    )
    assert key()  # (helper imported for the fixtures above)


async def test_unlicensed_agent_cannot_request_approval(mcp: Any, platform: FakePlatform) -> None:
    from tik_api.settings import get_settings

    get_settings().allow_sandbox_providers = False
    token = mint("usr_recruiter", RECRUITER_SCOPES, org="org_test", agent="copilot", run="run_test")
    failed, body = await mcp("list_verification_packages", {}, token)
    assert not failed and body == {"packages": [], "verification_available": False}
    args = {"candidate": CANDIDATE, "purpose": "pre_employment", "package_id": "pkg_01J9STD002"}
    failed, answer = await mcp("request_verification", args, token)
    assert failed and "provider-unavailable" in answer
    assert not platform.approvals and not platform.messages


class _Full:
    """A counter that is already past every limit; it keeps what was counted."""

    def __init__(self) -> None:
        self.keys: list[str] = []

    async def hit(self, key: str, window: int) -> int:
        self.keys.append(key)
        return 10_000


async def test_the_tools_have_their_own_limit(mcp: Any, app: Any) -> None:
    app.state.limiter = full = _Full()
    for tool, arguments in (
        ("list_verification_packages", {}),
        ("get_verification_package", {"package_id": "pkg_01J9STD002"}),
    ):
        failed, answer = await mcp(tool, arguments, mint("usr_recruiter", ["tik.packages:read"]), "org_test")
        assert failed and "rate-limited" in answer, answer
    assert len(full.keys) == 2 and all(key.startswith("mcp:") for key in full.keys)
