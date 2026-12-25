"""A tool of ``mcp/actions.py`` is the page's own route: one that acts, one refused, one that waits
for approval, one that only returns the page."""

from typing import Annotated, Any

import pytest
from fastapi import Depends
from httpx import AsyncClient

from tests.integration.test_mcp import CANDIDATE, RECRUITER_SCOPES, mcp, mint, signing_keys  # noqa: F401 - fixtures
from tik_api import security
from tik_api.platform.fake import FakePlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
DEP = security.current_principal
SCOPES = [*RECRUITER_SCOPES, "tik.requests:read", "tik.org:write"]


def agent(sub: str = "usr_recruiter", scopes: list[str] = SCOPES) -> str:
    return mint(sub, scopes, org="org_test", agent="copilot")


@pytest.fixture(autouse=True)
def caller(app: Any, client: AsyncClient) -> None:
    """``client`` is a person in their browser; a route behind a tool sees the tool's own caller."""
    person = app.dependency_overrides[DEP]

    async def who(found: Annotated[Any, Depends(person)]) -> Any:
        return security.CLEARED.get() or found

    app.dependency_overrides[DEP] = who


async def request(mcp: Any) -> str:  # noqa: F811
    failed, made = await mcp(
        "request_verification",
        {"candidate": CANDIDATE, "purpose": "pre_employment", "package_id": "pkg_01J9STD002"},
        agent(),
    )
    assert not failed, made
    return str(made["request_id"])


async def test_an_outward_action_waits_for_the_person(mcp: Any, platform: FakePlatform) -> None:  # noqa: F811
    made = await request(mcp)
    platform.policy = "approval"
    failed, waiting = await mcp("cancel_verification_request", {"request_id": made}, agent())
    assert not failed and waiting["status"] == "pending_approval" and waiting["approval_id"]
    failed, read = await mcp("get_verification_request", {"request_id": made}, agent())
    assert not failed and read["result"]["status"] == "awaiting_consent", read
    assert CANDIDATE["mobile"] not in str(read)
    platform.policy = "allow"
    failed, out = await mcp("cancel_verification_request", {"request_id": made}, agent())
    assert not failed and out["status"] == "ok", out
    assert out["result"] == {"id": made, "status": "cancelled"}
    assert CANDIDATE["name"] not in str(out) and CANDIDATE["mobile"] not in str(out)
    assert not any(field in str(out) for field in ("candidate_name", "candidate_contact", "checks", "invite"))
    assert out["link"].endswith("/requests/" + made)
    _, read = await mcp("get_verification_request", {"request_id": made}, agent())
    assert read["result"]["status"] == "cancelled"
    assert read["result"]["candidate_name"] == CANDIDATE["name"]


async def test_a_write_acts_and_says_how_to_undo_it(mcp: Any, platform: FakePlatform) -> None:  # noqa: F811
    failed, made = await mcp(
        "create_verification_package",
        {"name_fa": "بسته ما", "name_en": "Ours", "checks": [{"type": "identity"}]},
        agent("usr_admin"),
    )
    assert not failed and made["undo"] and not platform.approvals, made
    failed, out = await mcp(
        "update_verification_package", {"package_id": made["result"]["id"], "name_en": "Ours two"}, agent("usr_admin")
    )
    assert not failed and out["before"] == {"name_en": "Ours"}, out


async def test_a_critical_action_only_returns_the_page(mcp: Any) -> None:  # noqa: F811
    failed, out = await mcp("allow_report_reader", {"request_id": "vr_1", "user_id": "usr_viewer"}, agent())
    assert not failed and out["status"] == "requires_human" and out["link"].endswith("/requests/vr_1")


async def test_no_right_and_no_scope_mean_no(mcp: Any) -> None:  # noqa: F811
    made = await request(mcp)
    failed, text = await mcp("cancel_verification_request", {"request_id": made}, agent("usr_viewer"))
    assert failed and "Nothing was changed" in text
    failed, text = await mcp("get_verification_usage", {}, agent(scopes=RECRUITER_SCOPES))
    assert failed and "tik.org:write" in text


async def test_an_app_from_outside_and_a_closed_part_only_get_the_page(mcp: Any) -> None:  # noqa: F811
    made = await request(mcp)
    app = mint("usr_recruiter", SCOPES, org="org_test", agent="app", outside=True)
    failed, text = await mcp("get_verification_request", {"request_id": made}, app)
    assert failed and "own assistant" in text and f"/requests/{made}" in text
    failed, text = await mcp("get_verification_usage", {}, agent(scopes=RECRUITER_SCOPES))
    assert failed and "/settings" in text
    failed, out = await mcp(
        "dispute_check",
        {"check_id": "chk_1", "reason": "This result is not about me."},
        agent(scopes=[*SCOPES, "tik.checks:write"]),
    )
    assert not failed and out["status"] == "requires_human", out


async def test_the_scopes_for_tools_do_not_open_the_routes_to_an_agent(app: Any, client: AsyncClient) -> None:
    app.dependency_overrides.pop(DEP)
    headers = {"authorization": f"Bearer {agent()}", "x-resana-org": "org_test"}
    direct = await client.get("/v1/verification-requests", headers=headers)
    assert direct.status_code == 403 and "insufficient-scope" in direct.text
