import asyncio
import uuid
from collections.abc import Callable
from typing import Any

import asyncpg
import pytest
from httpx import AsyncClient

from tik_api.platform.fake import DEV_OTP_CODE, FakePlatform
from tik_common.national_id import with_check_digit

NATIONAL_ID = with_check_digit("049937089")  # a valid check digit; the sandbox provider knows it


async def _truncate(owner_url: str) -> None:
    connection = await asyncpg.connect(owner_url.replace("+asyncpg", ""))
    try:
        tables = await connection.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
        )
        names = ", ".join(f'"{row["tablename"]}"' for row in tables)
        await connection.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
    finally:
        await connection.close()


@pytest.fixture(autouse=True)
def clean_database(database_urls: tuple[str, str]) -> None:
    """Every test starts from empty tables (the container is shared by the session)."""
    asyncio.run(_truncate(database_urls[0]))


@pytest.fixture(autouse=True)
async def reference_data(app: Any) -> None:
    from tik_api.services.bootstrap import bootstrap
    from tik_api.settings import get_settings

    await bootstrap(app.state.sessionmaker, get_settings())


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


async def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json() if response.content else None


async def step_up(client: AsyncClient, body: dict[str, Any]) -> dict[str, str]:
    """Walk the whole step-up: send the code, check it, return the header that proves it."""
    challenge = await ok(await client.post("/v1/step-up/challenges", json=body), 201)
    token = await ok(
        await client.post(f"/v1/step-up/challenges/{challenge['challenge_id']}/verify", json={"code": DEV_OTP_CODE})
    )
    return {"X-Step-Up-Token": token["step_up_token"]}


def invite_token(platform: FakePlatform, index: int = -1) -> str:
    link = next(m["body"] for m in reversed(platform.messages) if "/c/" in m["body"])
    return link.split("/c/")[1].split()[0].strip()


@pytest.fixture
def candidate() -> dict[str, str]:
    return {"name": "لیلا رضایی", "mobile": "09121234567", "email": "leila@example.test"}


@pytest.fixture
def make_request(client: AsyncClient, candidate: dict[str, str], as_user: Callable[..., None]) -> Callable[..., Any]:
    async def make(package_id: str = "pkg_01J9STD003", **extra: Any) -> dict[str, Any]:
        as_user("usr_recruiter")
        body = {
            "package_id": package_id,
            "purpose": "pre_employment",
            "role_title": "کارشناس ریسک",
            "candidate": candidate,
            "external_ref": f"kadr:{uuid.uuid4().hex[:8]}",
            **extra,
        }
        return await ok(await client.post("/v1/verification-requests", json=body, headers=key()), 201)  # type: ignore[no-any-return]

    return make
