"""The relay with the real client against a stand-in Core: an audit entry is never lost while Core
is away, and one that Core refuses for good never holds up the events of everybody else."""

import json
from typing import Any

import anyio
import asyncpg
import httpx
import pytest
from alembic import command
from pydantic import AnyHttpUrl
from sqlalchemy import select

from tik_api.db import create_sessionmaker, set_tenant, system_session
from tik_api.events.outbox import AUDIT_TOPIC, audit
from tik_api.events.relay import relay_once
from tik_api.migrate import config
from tik_api.models.platform import OutboxEvent
from tik_api.models.wallet import RequestView
from tik_api.platform.http import HttpPlatform
from tik_api.settings import get_settings

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


class Core:
    """Answers as Core does: 403 for an organisation that removed the product."""

    def __init__(self) -> None:
        self.token = self.trail = 200
        self.taken: list[tuple[str | None, str]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(self.token, json={"access_token": "t", "expires_in": 3600})
        if self.trail != 200:
            return httpx.Response(self.trail, json={})
        body = json.loads(request.content)
        found = [(e["org_id"], str(e["action"])) for e in body["events"]]
        if any(org == "org_gone" for org, _ in found):
            return httpx.Response(403, json={"code": "org_not_installed"})
        self.taken += found
        return httpx.Response(202, json={"accepted": True})

    def client(self) -> HttpPlatform:
        settings = get_settings().model_copy(
            update={
                "platform_api_url": AnyHttpUrl("http://core/platform/v1"),
                "platform_token_url": AnyHttpUrl("http://core/token"),
            }
        )
        return HttpPlatform(settings, transport=httpx.MockTransport(self))


class Bus:
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def send_and_wait(self, topic: str, value: bytes, key: bytes, headers: list[tuple[str, bytes]]) -> None:
        self.sent.append(topic)


async def waiting(app: Any) -> set[str]:
    async with system_session(app.state.sessionmaker) as session:
        rows = await session.scalars(select(OutboxEvent).where(OutboxEvent.published_at.is_(None)))
        return {json.loads(row.payload)["data"]["action"] for row in rows if row.topic == AUDIT_TOPIC}


async def test_audit_entries_wait_for_core_and_a_refused_one_blocks_nobody(app: Any, client: httpx.AsyncClient) -> None:
    db, core, bus = app.state.sessionmaker, Core(), Bus()
    async with system_session(db) as session:
        for tenant, action in (
            ("org_gone", "one.refused"),
            ("org_gone", "account.deleted"),
            ("org_here", "two.taken"),
            ("personal", "three.personal"),
        ):
            audit(session, tenant_id=tenant, actor="usr_1", action=action, target="x_1")
        event = json.dumps({"data": {}}).encode()
        session.add(OutboxEvent(id="evt_plain", topic="tik.thing", key="k", payload=event))
    everything = {"one.refused", "account.deleted", "two.taken", "three.personal"}

    core.trail = 503  # Core is away
    assert await relay_once(db, bus, platform=core.client()) == 1
    assert bus.sent == ["tik.thing"]
    assert await waiting(app) == everything

    core.trail, core.token = 200, 400  # our own sign-in fails: that says nothing about the entries
    assert await relay_once(db, bus, platform=core.client()) == 0
    assert await waiting(app) == everything

    core.token = 200
    assert await relay_once(db, bus, platform=core.client()) == 4
    assert await waiting(app) == set()
    # what was set aside stays visible to the operator, deletions by themselves
    numbers = (await client.get("/metrics")).text
    assert 'tik_audit_entries_refused{kind="entry"} 1.0' in numbers
    assert 'tik_audit_entries_refused{kind="deletion"} 1.0' in numbers
    assert "tik_outbox_oldest_waiting_seconds 0.0" in numbers
    assert core.taken == [("org_here", "two.taken"), (None, "three.personal")]
    assert bus.sent == ["tik.thing"]
    assert await relay_once(db, bus, platform=core.client()) == 0


async def test_rows_that_waited_in_the_version_before_are_sent_once(
    database_urls: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The step before "refused" existed, with rows still waiting: up, sent once, down, up again."""
    monkeypatch.setenv("TIK_DATABASE_URL", database_urls[1])
    get_settings.cache_clear()
    core, bus, before = Core(), Bus(), "0003"
    table = "outbox"

    async def move(step: Any, target: str) -> None:
        await anyio.to_thread.run_sync(step, config(database_urls[0]), target)

    async def rows() -> list[tuple[str, bool]]:
        found = await owner.fetch(f"SELECT id, published_at FROM {table} ORDER BY id")  # noqa: S608
        return [(row["id"], row["published_at"] is not None) for row in found]

    async def check_views() -> None:
        # 0005 creates a fresh table. Read it as the normal, RLS-bound app role.
        engine, maker = create_sessionmaker(database_urls[1])
        try:
            async with maker() as session, session.begin():
                await set_tenant(session, "org_here")
                assert await session.scalar(select(RequestView.id).limit(1)) is None
        finally:
            await engine.dispose()

    owner = await asyncpg.connect(database_urls[0].replace("+asyncpg", ""))
    try:
        await move(command.downgrade, before)
        entry = {
            "tenantid": "org_here",
            "subject": "x_1",
            "data": {"actor": "usr_1", "action": "old.entry", "target": "x_1", "details": {}},
        }
        for key, topic, body in (("evt_a", AUDIT_TOPIC, entry), ("evt_b", "tik.thing", {})):
            await owner.execute(
                f"INSERT INTO {table} (id, topic, key, payload, created_at) "  # noqa: S608
                "VALUES ($1, $2, 'x_1', $3, now() - interval '1 hour')",
                key,
                topic,
                json.dumps(body).encode(),
            )
        await move(command.upgrade, "head")
        await check_views()
        assert await rows() == [("evt_a", False), ("evt_b", False)]
        engine, db = create_sessionmaker(database_urls[1])
        try:
            assert await relay_once(db, bus, platform=core.client()) == 2
            assert await relay_once(db, bus, platform=core.client()) == 0
        finally:
            await engine.dispose()
        await move(command.downgrade, before)
        assert await rows() == [("evt_a", True), ("evt_b", True)]
        await move(command.upgrade, "head")
        await check_views()
        engine, db = create_sessionmaker(database_urls[1])
        try:
            assert await relay_once(db, bus, platform=core.client()) == 0
        finally:
            await engine.dispose()
    finally:
        await move(command.upgrade, "head")
        await owner.close()
        get_settings.cache_clear()
    assert [action for _, action in core.taken] == ["old.entry"]
    assert bus.sent == ["tik.thing"]
