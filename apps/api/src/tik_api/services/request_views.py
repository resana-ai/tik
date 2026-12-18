"""Keep private verification list queries on the server, never their results."""

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.models.platform import UserTombstone
from tik_api.models.wallet import RequestView
from tik_api.schemas.requests import RequestViewCreate, RequestViewOut
from tik_api.services.common import seal, unseal

MAX_PINS = 20


async def lock_owner(session: AsyncSession, user_id: str) -> None:
    """Serialize a user's pins with erasure and simultaneous edits on another device."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext('tik.request_views'), hashtext(:user_id))"),
        {"user_id": user_id},
    )


def unpack(row: RequestView) -> RequestViewOut:
    body = RequestViewCreate.model_validate_json(unseal(row.tenant_id, row.payload_enc))
    return RequestViewOut(id=row.id, name=body.name, filters=body.filters)


async def pins(session: AsyncSession, org_id: str, user_id: str) -> list[RequestViewOut]:
    rows = await session.scalars(
        select(RequestView)
        .where(RequestView.tenant_id == org_id, RequestView.user_id == user_id)
        .order_by(RequestView.created_at.desc(), RequestView.id.desc())
    )
    return [unpack(row) for row in rows]


async def pin(session: AsyncSession, org_id: str, user_id: str, body: RequestViewCreate) -> str:
    await lock_owner(session, user_id)
    if await session.get(UserTombstone, user_id):
        raise Problem(403, "forbidden", "Account unavailable")
    existing = await pins(session, org_id, user_id)
    if any(item.name.casefold() == body.name.casefold() for item in existing):
        raise Problem(409, "request-view-name-taken", "Use a different view name")
    if len(existing) >= MAX_PINS:
        raise Problem(409, "request-view-limit", "Unpin a view first")
    row = RequestView(
        id=new_id("rv"),
        tenant_id=org_id,
        user_id=user_id,
        payload_enc=seal(org_id, body.model_dump_json(exclude_none=True)),
    )
    session.add(row)
    return row.id


async def unpin(session: AsyncSession, org_id: str, user_id: str, view_id: str) -> None:
    await lock_owner(session, user_id)
    removed = await session.scalar(
        delete(RequestView)
        .where(RequestView.tenant_id == org_id, RequestView.user_id == user_id, RequestView.id == view_id)
        .returning(RequestView.id)
    )
    if not removed:
        raise Problem(404, "not-found", "View not found")
