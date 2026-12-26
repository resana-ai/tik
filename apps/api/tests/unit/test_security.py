import pytest

from tik_api.security import actor_of, is_staff, principal_from_claims


def test_a_gateway_token_names_the_person_the_agent_and_the_run() -> None:
    claims = {
        "sub": "usr_1",
        "scope": "tik.requests:write tik.reports:read",
        "token_type": "exchanged",
        "org_id": "org_1",
        "act": {"sub": "resana-core", "run": "run_9", "agent": "kadr-recruiter"},
        "azp": "copilot",
    }
    principal = principal_from_claims(claims, "t", None)
    assert (principal.sub, principal.org_id, principal.agent, principal.run_id) == (
        "usr_1",
        "org_1",
        "kadr-recruiter",
        "run_9",
    )
    assert principal.kind == "agent" and principal.is_agent and not principal.is_human
    assert principal.client_id == "copilot"


def test_the_header_names_the_organisation_of_a_person_token() -> None:
    principal = principal_from_claims({"sub": "usr_1", "scope": "tik.packages:read"}, "t", "org_2")
    assert principal.org_id == "org_2" and principal.kind == "user" and principal.is_human


def test_a_chain_of_delegations_keeps_the_outermost_agent_and_the_first_run() -> None:
    act = {"sub": "resana-core", "agent": "outer", "act": {"sub": "resana-core", "run": "run_1", "agent": "inner"}}
    assert actor_of(act) == ("outer", "run_1")
    assert actor_of(None) == (None, None) and actor_of({"run": "x"}) == (None, None)


def test_a_service_token_is_not_a_person() -> None:
    principal = principal_from_claims({"sub": "tik", "scope": "", "token_type": "service"}, "t", None)
    assert principal.kind == "service" and not principal.is_human


def test_staff_needs_the_staff_scope_and_the_configured_list(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from tik_api.settings import get_settings

    staff = principal_from_claims({"sub": "usr_ops", "scope": "tik.ops:write"}, "t", None)
    other = principal_from_claims({"sub": "usr_x", "scope": "tik.ops:write"}, "t", None)
    plain = principal_from_claims({"sub": "usr_ops", "scope": "tik.packages:read"}, "t", None)
    monkeypatch.setattr(get_settings(), "ops_user_ids", [])
    assert is_staff(staff) and is_staff(other) and not is_staff(plain)
    monkeypatch.setattr(get_settings(), "ops_user_ids", ["usr_ops"])
    assert is_staff(staff) and not is_staff(other)


@pytest.mark.anyio
async def test_audit_records_go_to_core_and_a_refused_one_does_not_block_the_rest() -> None:
    import json

    from tik_api.errors import Problem
    from tik_api.events.relay import audit_record, send_audit
    from tik_api.models.platform import OutboxEvent
    from tik_api.platform.fake import FakePlatform

    def row(actor: str, org: str, agent: str | None = None) -> OutboxEvent:
        event = {
            "tenantid": org,
            "data": {
                "actor": actor,
                "agent": agent,
                "action": "check.inputs",
                "target": "chk_1",
                "details": {"run_id": "r1"},
            },
        }
        return OutboxEvent(id="e", topic="core.audit.ingest", key="k", payload=json.dumps(event).encode())

    record = audit_record(row("usr_1", "org_a", "copilot").payload)
    assert record["actor"] == {"type": "agent", "id": "usr_1", "agent": "copilot"} and record["org_id"] == "org_a"
    assert audit_record(row("usr_1", "personal").payload)["org_id"] is None

    class Picky(FakePlatform):
        async def record_audit(self, events):  # type: ignore[no-untyped-def]
            if any(e["org_id"] == "org_bad" for e in events):
                raise Problem(403, "org-not-installed", "not installed")
            await super().record_audit(events)

    platform = Picky()
    await send_audit(platform, [row("usr_1", "org_a"), row("usr_2", "org_bad"), row("usr_3", "org_a")])
    assert [e["actor"]["id"] for e in platform.audit_events] == ["usr_1", "usr_3"]
