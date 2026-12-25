"""An owner can ask for one incomplete check without seeing the candidate's evidence."""

from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.conftest import NATIONAL_ID, invite_token, ok, step_up
from tests.integration.test_employer_flow import consent_all
from tests.integration.worker import build, drain
from tik_api.platform.fake import DEV_OTP_CODE, FakePlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_correction_selects_one_consented_document_and_reuses_the_authorised_portal(
    client: AsyncClient,
    platform: FakePlatform,
    make_request: Any,
    as_user: Any,
) -> None:
    path = "/v1/verification-requests"
    other = await make_request("pkg_01J9STD003")
    mine = await make_request("pkg_01J9STD003")
    picked = next(c["id"] for c in mine["checks"] if c["type"] == "degree")
    remind = f"{path}/{mine['id']}/remind"
    pre = await client.post(remind, params={"check_id": picked})
    assert pre.status_code == 409
    await consent_all(client, platform, as_user)
    as_user("usr_recruiter")
    filtered = await ok(await client.get(path, params={"check_status": "awaiting_input", "limit": 1}))
    assert filtered["total"] == 1
    assert filtered["items"][0]["id"] == mine["id"]
    assert filtered["items"][0]["awaiting_input"] == len(mine["checks"])
    assert filtered["items"][0]["awaiting_provider"] == 0
    assert (await client.get(path, params={"check_status": "unknown"})).status_code == 422
    before = len(platform.messages)
    foreign = await client.post(f"{path}/{other['id']}/remind", params={"check_id": picked})
    assert foreign.status_code == 404
    assert len(platform.messages) == before
    result = await ok(await client.post(remind, params={"check_id": picked}), 202)
    assert result == {"status": "sent"}
    links = [m["body"] for m in platform.messages[before:]]
    assert links
    assert all(f"/checks/{picked}?correction=1" in body for body in links)
    assert all("identity" not in body and NATIONAL_ID not in body for body in links)
    sent = len(platform.messages)
    assert (await client.post(remind, params={"check_id": picked})).status_code == 429
    assert len(platform.messages) == sent
    as_user("usr_leila")
    token = invite_token(platform).split("/checks/")[0]
    reopened = await ok(await client.get(f"/v1/candidate-invites/{token}"))
    assert any(c["id"] == picked and c["status"] == "awaiting_input" for c in reopened["checks"])
    file = await ok(
        await client.post(
            "/v1/uploads",
            data={"kind": "document"},
            files={"file": ("evidence.pdf", b"%PDF-1.4 proof", "application/pdf")},
        ),
        201,
    )
    form = {
        "university": "دانشگاه ملی ایران",
        "level": "bachelor",
        "field": "مهندسی کامپیوتر",
        "graduation_year": 1396,
        "degree_number": "123450",
        "document_file_ids": [file["file_id"]],
    }
    url = f"/v1/checks/{picked}/inputs"
    assert (await client.post(url, json={"degree": form})).status_code == 401
    proof = await step_up(
        client,
        {
            "purpose": "degree_authorization",
            "check_id": picked,
            "degree": {
                "file_ids": form["document_file_ids"],
                "university": form["university"],
                "degree_number": form["degree_number"],
            },
        },
    )
    assert (await ok(await client.post(url, json={"degree": form}, headers=proof)))["next"] == "queued"
    as_user("usr_recruiter")
    assert (await client.post(remind, params={"check_id": picked})).status_code == 409
    assert (await ok(await client.get(path, params={"check_status": "awaiting_input"})))["items"][0][
        "awaiting_input"
    ] == len(mine["checks"]) - 1


async def test_provider_timeout_is_filtered_separately_and_cannot_trigger_a_correction(
    client: AsyncClient,
    app: Any,
    platform: FakePlatform,
    make_request: Any,
    as_user: Any,
) -> None:
    path = "/v1/verification-requests"
    request = await make_request("pkg_01J9STD002")
    ids = await consent_all(client, platform, as_user)
    target = ids["by_type"]["identity"][0]
    started = await ok(
        await client.post(
            f"/v1/checks/{target}/inputs", json={"identity": {"national_id": NATIONAL_ID, "mobile": "09129999999"}}
        )
    )
    await ok(
        await client.post(
            f"/v1/checks/{target}/otp/confirm",
            json={"challenge_id": started["challenge"]["challenge_id"], "code": DEV_OTP_CODE},
        )
    )
    runner, _, _ = build(app)
    await drain(runner)
    as_user("usr_recruiter")
    waiting = await ok(await client.get(path, params={"check_status": "awaiting_provider", "status": "in_progress"}))
    assert waiting["total"] == 1
    assert waiting["items"][0]["id"] == request["id"]
    assert waiting["items"][0]["awaiting_provider"] == 1
    assert waiting["items"][0]["awaiting_input"] == 0
    assert (await ok(await client.get(path, params={"check_status": "awaiting_input"})))["total"] == 0
    before = len(platform.messages)
    assert (await client.post(f"{path}/{request['id']}/remind", params={"check_id": target})).status_code == 409
    assert len(platform.messages) == before
