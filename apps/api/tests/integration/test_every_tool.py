"""Every tool of ``mcp/actions.py`` is called once with valid values and reaches a real route.

A tool that names a route which is not there, or sends it something it cannot read, looks fine until
a person asks for it. ``STEPS`` are valid calls that must succeed, in this order. ``UNKNOWN`` are
tools whose thing only a longer story makes (another test has it): they get valid values and an id
that does not exist, and the route must answer that there is no such thing.
"""

import re
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

import pytest
from fastapi import Depends
from httpx import AsyncClient

from tests.integration.conftest import ok, step_up
from tests.integration.test_employer_flow import consent_all
from tests.integration.test_lifecycle import finished_identity_request
from tests.integration.test_mcp import mcp, mint, signing_keys  # noqa: F401 - fixtures
from tik_api import security
from tik_api.mcp import Authority, registry
from tik_api.mcp.actions import ACTIONS
from tik_api.mcp.registry import REQUIRED, _versioned, inputs, routes
from tik_api.platform.fake import FakePlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def CURRENT(action: Any) -> str | None:  # noqa: N802
    return action.current  # type: ignore[no-any-return]


NONE = "x_none"
EARLIER: set[str] = set()
SCOPES = sorted({action.scope for action in ACTIONS})
# who calls: the company's admin, unless the tool belongs to the person who is checked
ABOUT_ME = {
    "list_requests_about_me", "get_report_about_me", "list_my_consents", "list_my_referees", "name_my_referees",
    "replace_my_referee", "use_credential_for_check", "save_check_to_wallet", "get_notice", "answer_notice",
    "dispute_check", "get_dispute", "withdraw_dispute", "get_identity_check", "list_self_checks", "get_self_check",
    "get_credential", "set_credential_visibility", "get_profile_verification", "list_shares", "get_share",
    "list_share_views", "get_my_settings", "update_my_settings", "search_universities",
}  # fmt: skip
REFEREES = [
    {"name": "الف الف", "relationship": "manager", "contact": "09350000001"},
    {"name": "ب ب", "relationship": "client", "contact": "09350000002"},
    {"name": "ج ج", "relationship": "peer", "contact": "ref3@example.test"},
]
STEPS: list[tuple[str, dict[str, Any], str]] = [
    ("get_verification_package", {"package_id": "pkg_01J9STD002"}, ""),
    (
        "create_verification_package",
        {"name_fa": "بسته ما", "name_en": "Ours", "checks": [{"type": "identity"}]},
        "package:id",
    ),
    ("update_verification_package", {"package_id": "$package", "name_en": "Ours two"}, ""),
    ("archive_verification_package", {"package_id": "$package"}, ""),
    ("get_verification_request", {"request_id": "$done"}, ""),
    ("get_verification_timeline", {"request_id": "$done"}, ""),
    ("list_report_versions", {"request_id": "$done"}, ""),
    ("get_report_about_me", {"request_id": "$done"}, ""),
    ("save_check_to_wallet", {"check_id": "$check"}, "card:credential_id"),
    ("get_credential", {"credential_id": "$card"}, ""),
    ("set_credential_visibility", {"credential_id": "$card", "visibility": False}, ""),
    ("get_share", {"share_id": "$share"}, ""),
    ("list_share_views", {"share_id": "$share"}, ""),
    ("name_my_referees", {"request_id": "$references", "referees": REFEREES}, ""),
    ("list_my_referees", {"request_id": "$references"}, "referee:items.0.id"),
    ("replace_my_referee", {"reference_id": "$referee", "contact": "09350000009"}, ""),
    ("send_candidate_notice", {"request_id": "$done", "check_ids": ["$check"], "response_days": 5}, "notice:id"),
    ("get_notice", {"notice_id": "$notice"}, ""),
    ("answer_notice", {"notice_id": "$notice", "response": "این مورد درست نیست."}, ""),
    ("dispute_check", {"check_id": "$check", "reason": "نام من با این املا نیست و باید اصلاح شود."}, "dispute:id"),
    ("get_dispute", {"dispute_id": "$dispute"}, ""),
    ("withdraw_dispute", {"dispute_id": "$dispute"}, ""),
    ("remind_verification_candidate", {"request_id": "$open"}, ""),
    ("cancel_verification_request", {"request_id": "$open"}, ""),
    ("update_my_settings", {"language": "en"}, ""),
]
UNKNOWN: dict[str, dict[str, Any]] = {
    "use_credential_for_check": {"check_id": NONE, "credential_id": NONE},
    "get_identity_check": {"check_id": NONE},
    "get_self_check": {"check_id": NONE},
}


async def test_a_change_can_read_the_item_it_changes() -> None:
    """``If-Match`` needs the version, so the address it is read from must exist."""
    for action in ACTIONS:
        _method, path = action.route.split(" ")
        if _versioned(routes()[action.route]):
            source = re.sub(r"{\w+}", "{}", f"GET {CURRENT(action) or path}")
            assert source in {re.sub(r"{\w+}", "{}", name) for name in routes()}, action.name


def _fill(value: Any, known: dict[str, Any]) -> Any:
    if isinstance(value, dict):
        return {key: _fill(one, known) for key, one in value.items()}
    if isinstance(value, list):
        return [_fill(one, known) for one in value]
    return known[value[1:]] if isinstance(value, str) and value.startswith("$") else value


async def walk(call: Callable[..., Awaitable[dict[str, Any]]], known: dict[str, Any]) -> None:
    page = {a.name for a in ACTIONS if a.authority is Authority.CRITICAL and not getattr(a, "after_yes", False)}
    named = {step[0] for step in STEPS} | set(UNKNOWN) | EARLIER
    plain: list[tuple[str, dict[str, Any], str]] = [
        (action.name, {}, "")
        for action in ACTIONS
        if action.name not in named and (action.name in page or not any(f.default is REQUIRED for f in inputs(action)))
    ]
    left = {a.name for a in ACTIONS} - named - {name for name, _, _ in plain}
    assert not left, f"no valid call for {sorted(left)}"
    wrong: dict[str, str] = {}
    for name, given, keep in [*STEPS, *((name, args, "") for name, args in UNKNOWN.items()), *plain]:
        if name in page:
            continue  # it never acts: test_a_critical_action_only_returns_the_page
        try:
            answer = await call(name, **_fill(given, known))
        except KeyError as exc:
            wrong[name] = f"an earlier call did not give {exc}"
            continue
        said = str(answer["content"][0]["text"]) if answer.get("content") else ""
        if name in UNKNOWN:
            if not answer.get("isError") or not re.search(r"\bnot-found\b|-not-found:", said):
                wrong[name] = f"expected no such thing: {said[:300]}"
        elif answer.get("isError"):
            wrong[name] = said[:300]
        elif (done := answer["structuredContent"]).get("status") != "ok":
            wrong[name] = str(done)[:300]
        elif keep:
            found = done["result"]
            for part in keep.split(":", 1)[1].split("."):
                found = found[int(part)] if isinstance(found, list) else found[part]
            known[keep.split(":", 1)[0]] = found
    assert not wrong, "\n" + "\n".join(f"{name}: {why}" for name, why in wrong.items())


async def test_every_tool_reaches_its_route_with_valid_values(
    app: Any,
    client: AsyncClient,
    platform: FakePlatform,
    make_request: Any,
    as_user: Any,
    mcp: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def unlimited(*_: Any) -> None: ...

    monkeypatch.setattr(registry, "count_call", unlimited)
    references = await make_request("pkg_01J9STD004")
    await consent_all(client, platform, as_user)
    made, done = await finished_identity_request(client, app, platform, make_request, as_user)
    known: dict[str, Any] = {"references": references["id"], "done": made["id"], "check": done["check"]}
    as_user("usr_leila")
    card = await ok(await client.post(f"/v1/checks/{done['check']}/add-to-wallet"), 201)
    body = {"credential_ids": [card["credential_id"]], "audience": {"type": "link"}, "expires_in_days": 30}
    proof = await step_up(client, {"purpose": "share", "share": body})
    known["share"] = (await ok(await client.post("/v1/shares", json=body, headers=proof), 201))["id"]
    known["open"] = (await make_request("pkg_01J9STD002"))["id"]
    person = app.dependency_overrides[security.current_principal]

    async def who(found: Annotated[Any, Depends(person)]) -> Any:
        return security.CLEARED.get() or found

    app.dependency_overrides[security.current_principal] = who

    async def call(name: str, **arguments: Any) -> dict[str, Any]:
        mine = name in ABOUT_ME
        token = mint("usr_leila" if mine else "usr_admin", SCOPES)
        failed, said = await mcp(name, arguments, token, None if mine else "org_test")
        return {"isError": True, "content": [{"text": said}]} if failed else {"structuredContent": said}

    await walk(call, known)
