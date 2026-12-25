"""Pinned request filters travel between signed-in devices. Applicant results never do."""

import asyncio
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from tests.integration.conftest import key, ok
from tik_api.db import set_tenant, system_session
from tik_api.events.handlers import member_removed, org_closed
from tik_api.models.wallet import ReportAccess, RequestView
from tik_api.services import dsr

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
VIEWS = "/v1/me/request-views"
REQUESTS = "/v1/verification-requests"
FILTERS: dict[str, str | bool] = {"status": "awaiting_consent", "sort": "due", "q": "لیلا", "overdue": False}
DRAFT = {"name": "روزانه", "filters": FILTERS}


async def test_pinned_query_on_another_device_reads_fresh_results_and_each_readers_grants(
    app: Any, client: AsyncClient, as_user: Any, make_request: Any
) -> None:
    first = await make_request()
    saved = await ok(await client.post(VIEWS, json=DRAFT, headers=key()), 201)
    assert set(saved) == {"id"}
    second = await make_request()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://device-2",
        headers={"X-Resana-Org": "org_test"},
    ) as other:
        response = await other.get(VIEWS)
        assert response.headers["cache-control"] == "private, no-store"
        assert response.json()["items"] == [{**saved, **DRAFT}]
        filters = response.json()["items"][0]["filters"]
        page = await ok(await other.get(REQUESTS, params=filters))
        assert {r["id"] for r in page["items"]} == {first["id"], second["id"]}
        del filters["q"]
        as_user("usr_manager")
        assert (await ok(await other.get(VIEWS)))["items"] == []
        assert (await other.delete(f"{VIEWS}/{saved['id']}")).status_code == 404
        empty = await ok(await other.get(REQUESTS, params=filters))
        assert empty["total"] == 0
        assert not empty["by_status"]
        async with system_session(app.state.sessionmaker) as db:
            db.add(ReportAccess(tenant_id="org_test", user_id="usr_manager", request_id=second["id"]))
        shared = await ok(await other.get(REQUESTS, params=filters))
        assert [r["id"] for r in shared["items"]] == [second["id"]]
        assert shared["by_status"] == {"awaiting_consent": 1}
        assert (await other.get(f"{REQUESTS}/{first['id']}")).status_code == 404
        assert (await other.get(f"{REQUESTS}/{second['id']}")).status_code == 200
        assert (await other.get(f"{REQUESTS}/{first['id']}/timeline")).status_code == 404
        assert (await other.get(f"{REQUESTS}/{second['id']}/timeline")).status_code == 200
    as_user("usr_other")
    assert (await client.get(VIEWS)).status_code == 403
    assert (await ok(await client.get(VIEWS, headers={"X-Resana-Org": "org_other"})))["items"] == []
    as_user("usr_recruiter")
    assert (await client.delete(f"{VIEWS}/{saved['id']}")).status_code == 204
    assert (await ok(await client.get(VIEWS)))["items"] == []


async def test_pins_allow_only_named_filters_and_disallow_non_human_callers(
    client: AsyncClient,
    as_user: Any,
) -> None:
    for extra in (
        {"cursor": "next"},
        {"candidate_id": "u1"},
        {"selected": ["vr_1"]},
        {"sort": "contact"},
        {"check_status": "unknown"},
    ):
        bad = {**DRAFT, "filters": {**FILTERS, **extra}}
        assert (await client.post(VIEWS, json=bad, headers=key())).status_code == 422
    assert (await client.post(VIEWS, json={**DRAFT, "name": "  "}, headers=key())).status_code == 422
    await ok(await client.post(VIEWS, json=DRAFT, headers=key()), 201)
    assert (await client.post(VIEWS, json=DRAFT, headers=key())).status_code == 409
    as_user("usr_admin", agent="assistant")
    assert (await client.get(VIEWS)).status_code == 403
    as_user("usr_admin", kind="service")
    assert (await client.post(VIEWS, json=DRAFT, headers=key())).status_code == 403


async def test_private_search_erasure_even_when_owner_has_no_candidate_subject(
    app: Any,
    client: AsyncClient,
    platform: Any,
) -> None:
    saved = await ok(await client.post(VIEWS, json=DRAFT, headers=key()), 201)
    async with system_session(app.state.sessionmaker) as db:
        encrypted = await db.scalar(select(RequestView.payload_enc))
        assert encrypted
        assert "لیلا" not in encrypted
        assert "روزانه" not in encrypted
        exported = await dsr.export_for(db, "usr_admin")
        assert exported["request_views"] == [{"org_id": "org_test", **saved, **DRAFT}]
        await dsr.delete_for(db, platform, "usr_admin")
    assert (await ok(await client.get(VIEWS)))["items"] == []
    assert (await client.post(VIEWS, json=DRAFT, headers=key())).status_code == 403


async def test_removed_members_and_closed_organisations_lose_their_pins(
    app: Any,
    client: AsyncClient,
    platform: Any,
    as_user: Any,
) -> None:
    await ok(await client.post(VIEWS, json=DRAFT, headers=key()), 201)
    as_user("usr_recruiter")
    await ok(await client.post(VIEWS, json=DRAFT, headers=key()), 201)
    async with system_session(app.state.sessionmaker) as db:
        await member_removed(db, platform, {"data": {"org_id": "org_test", "user_id": "usr_recruiter"}})
    assert (await ok(await client.get(VIEWS)))["items"] == []
    as_user("usr_admin")
    assert len((await ok(await client.get(VIEWS)))["items"]) == 1
    async with system_session(app.state.sessionmaker) as db:
        await org_closed(db, platform, {"data": {"org_id": "org_test"}})
    assert (await ok(await client.get(VIEWS)))["items"] == []


async def test_status_only_viewer_cannot_infer_applicant_from_filtered_links(
    app: Any,
    client: AsyncClient,
    make_request: Any,
    as_user: Any,
) -> None:
    first = await make_request()
    async with system_session(app.state.sessionmaker) as db:
        db.add(ReportAccess(tenant_id="org_test", user_id="usr_viewer", request_id=first["id"]))
    as_user("usr_viewer")
    assert (await ok(await client.get(REQUESTS, params=FILTERS)))["total"] == 0
    assert (await ok(await client.get(REQUESTS, params={"external_ref": first["external_ref"]})))["total"] == 0
    page = await ok(await client.get(REQUESTS, params={"status": "awaiting_consent"}))
    assert page["total"] == 1
    detail = await ok(await client.get(f"{REQUESTS}/{first['id']}"))
    for response in (page["items"][0], detail):
        assert response["id"] == first["id"]
        assert response["candidate_name"] is None
        assert response["external_ref"] is None
        assert response["role_title"] is None
    assert detail["candidate_contact"] is None
    assert not detail["invite"]
    assert all(not item["params"] for item in detail["checks"])
    events = await ok(await client.get(f"{REQUESTS}/{first['id']}/timeline"))
    assert all(set(item) == {"at", "event"} for item in events["items"])


async def test_simultaneous_pins_remain_unique_and_tenant_rls_applies_without_an_app_filter(
    app: Any,
    client: AsyncClient,
) -> None:
    replies = await asyncio.gather(
        client.post(VIEWS, json=DRAFT, headers=key()),
        client.post(VIEWS, json=DRAFT, headers=key()),
    )
    assert sorted(reply.status_code for reply in replies) == [201, 409]
    async with app.state.sessionmaker() as db, db.begin():
        await set_tenant(db, "org_other")
        assert not (await db.scalars(select(RequestView))).all()
    async with app.state.sessionmaker() as db, db.begin():
        await set_tenant(db, "org_test")
        assert len((await db.scalars(select(RequestView))).all()) == 1
    for number in range(1, 20):
        await ok(await client.post(VIEWS, json={**DRAFT, "name": f"Shift {number}"}, headers=key()), 201)
    capped = await client.post(VIEWS, json={**DRAFT, "name": "One too many"}, headers=key())
    assert capped.status_code == 409
    assert len((await ok(await client.get(VIEWS)))["items"]) == 20
