"""Stable review queues and versioned approvals on an isolated operations session."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from tests.integration.conftest import ok
from tests.integration.test_lifecycle import STAFF
from tik_api import clock
from tik_api.db import system_session
from tik_api.models.people import QuestionnaireTemplate
from tik_api.pagination import paginate_ascending

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_tied_queue_and_published_questionnaire_versions(client, app, as_user):
    as_user("usr_ops", scopes=STAFF)
    clock.freeze(clock.now())
    async with system_session(app.state.sessionmaker) as db:
        current = await db.scalar(
            select(QuestionnaireTemplate)
            .where(QuestionnaireTemplate.role_family == "technical", QuestionnaireTemplate.lang == "en")
            .order_by(QuestionnaireTemplate.version.desc())
        )
        assert current
        questions = current.questions
        version = current.version

    async def propose() -> str:
        rejected = await client.post(
            "/v1/ops/questionnaires", json={"role_family": "technical", "lang": "en", "questions": questions[:2]}
        )
        assert rejected.status_code == 422
        task = await ok(
            await client.post(
                "/v1/ops/questionnaires", json={"role_family": "technical", "lang": "en", "questions": questions}
            ),
            202,
        )
        assert task["status"] == "awaiting_second_approval"
        return str(task["task_id"])

    submitted = [await propose() for _ in range(3)]
    path = "/v1/ops/tasks"
    params = {"kind": "questionnaire_release", "limit": 2}
    first = await ok(await client.get(path, params=params))
    clock.travel(timedelta(minutes=1))
    newer = await propose()
    last = await ok(await client.get(path, params={**params, "cursor": first["next_cursor"]}))
    assert last["next_cursor"] is None
    assert [i["id"] for i in first["items"] + last["items"]] == sorted(submitted, reverse=True)
    assert (await ok(await client.get(path, params=params)))["items"][0]["id"] == newer
    assert (await client.get(path, params={"cursor": "expired-page"})).status_code == 400
    record = f"{path}/{newer}"
    assert (await ok(await client.get(record)))["context"]["questions"] == questions
    approve = {"decision": {"outcome": "release"}, "reason": "checked independently"}
    assert (await client.post(record + "/decisions", json=approve)).status_code == 403
    as_user("usr_ops2", scopes=STAFF)
    assert (
        await client.post(record + "/decisions", json={**approve, "decision": {"outcome": "different"}})
    ).status_code == 409
    done = await ok(await client.post(record + "/decisions", json=approve))
    assert done["status"] == "done" and done["second_approver"] == "usr_ops2"
    assert (await client.post(record + "/decisions", json=approve)).status_code == 409
    assert (await client.post(record + "/claim")).status_code == 409
    closed = await ok(await client.get(path, params={**params, "status": "done"}))
    assert [i["id"] for i in closed["items"]] == [newer]
    assert newer not in [i["id"] for i in (await ok(await client.get(path, params=params)))["items"]]

    async with system_session(app.state.sessionmaker) as db:
        pages: list[QuestionnaireTemplate] = []
        cursor = None
        while True:
            rows, cursor = await paginate_ascending(
                db,
                select(QuestionnaireTemplate),
                key=QuestionnaireTemplate.role_family,
                id_=QuestionnaireTemplate.id,
                limit=2,
                cursor=cursor,
            )
            pages.extend(rows)
            if cursor is None:
                break
        seen = [(row.role_family, row.id) for row in pages]
        assert seen == sorted(set(seen))
        versions = [row.version for row in pages if row.role_family == "technical" and row.lang == "en"]
        assert max(versions) == version + 1
