"""Selective sharing: build a share, confirm it, revoke it, count who looked (spec §3, §6)."""

from typing import Annotated, Any

import segno
from fastapi import APIRouter, Depends, Header, Request, Response, status
from sqlalchemy import select

from tik_api.deps import PersonalDB, PlatformDep, SystemDB
from tik_api.errors import Problem, problem_responses
from tik_api.models.wallet import Share, ShareView
from tik_api.ratelimit import check as rate_check
from tik_api.schemas.wallet import ShareCreate, ShareOut
from tik_api.security import Principal, bearer, decode_token, principal_from_claims, require_person
from tik_api.services import shares
from tik_api.services.common import get_or_404
from tik_api.settings import get_settings

router = APIRouter(tags=["shares"])
Write = Annotated[Principal, Depends(require_person("tik.shares:write"))]
Read = Annotated[Principal, Depends(require_person("tik.credentials:read"))]


async def _own(session: PersonalDB, principal: Principal, share_id: str) -> Share:
    share = await get_or_404(session, Share, share_id)
    if share.user_id != principal.sub:
        raise Problem(404, "not-found", "Not found")
    return share


@router.post(
    "/shares",
    status_code=status.HTTP_201_CREATED,
    summary="Create a share (needs a one-time code bound to its contents)",
    responses=problem_responses(401, 409, 422),
)
async def create_share(
    body: ShareCreate, principal: Write, session: PersonalDB, platform: PlatformDep, http: Request, response: Response
) -> ShareOut:
    await rate_check(http, response, "share_create", principal.sub)
    share = await shares.create_share(session, platform, get_settings(), principal, body)
    response.headers["Location"] = f"/v1/shares/{share.id}"
    return shares.share_view(share, get_settings())


@router.get("/shares", summary="My shares, with status and views")
async def list_shares(principal: Read, session: PersonalDB) -> dict[str, list[ShareOut]]:
    rows = (
        await session.scalars(
            select(Share).where(Share.user_id == principal.sub).order_by(Share.created_at.desc()).limit(200)
        )
    ).all()
    return {"items": [shares.share_view(s, get_settings()) for s in rows]}


@router.get("/shares/{share_id}", summary="One share")
async def get_share(share_id: str, principal: Read, session: PersonalDB) -> ShareOut:
    return shares.share_view(await _own(session, principal, share_id), get_settings())


@router.post(
    "/shares/{share_id}/confirm",
    summary="Approve a share an agent prepared, with a one-time code bound to it",
    responses=problem_responses(401, 410),
)
async def confirm_share(share_id: str, principal: Write, session: PersonalDB, platform: PlatformDep) -> ShareOut:
    share = await shares.confirm_share(session, platform, principal, share_id)
    return shares.share_view(share, get_settings())


@router.delete("/shares/{share_id}", status_code=204, summary="Revoke at once: the link answers 410 from now on")
async def revoke_share(share_id: str, principal: Write, session: PersonalDB) -> Response:
    await shares.revoke_share(session, await _own(session, principal, share_id))
    return Response(status_code=204)


@router.get("/shares/{share_id}/views", summary="Who looked: time and kind, never an address")
async def share_views(share_id: str, principal: Read, session: PersonalDB) -> dict[str, Any]:
    share = await _own(session, principal, share_id)
    rows = (
        await session.scalars(
            select(ShareView).where(ShareView.share_id == share.id).order_by(ShareView.viewed_at.desc()).limit(200)
        )
    ).all()
    return {
        "view_count": share.view_count,
        "items": [{"viewed_at": v.viewed_at, "viewer_kind": v.viewer_kind, "org_id": v.org_id} for v in rows],
    }


@router.get(
    "/shares/{share_id}/qr",
    summary="A QR code of the share's link, as SVG",
    responses={200: {"content": {"image/svg+xml": {}}}},
)
async def share_qr(share_id: str, principal: Read, session: PersonalDB) -> Response:
    share = await _own(session, principal, share_id)
    if shares.share_state(share) != "active":
        raise Problem(410, "share-unavailable", "This share is expired or revoked")
    import io

    buffer = io.BytesIO()
    segno.make(shares.share_url(get_settings(), share.id), error="m").save(
        buffer, kind="svg", scale=6, border=2, dark="#111111", xmldecl=False
    )
    return Response(buffer.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "private, no-store"})


async def _viewer_org(request: Request, session: SystemDB, platform: PlatformDep, org: str | None) -> str | None:
    """The organisation a signed-in verifier acts for, when they are a member; links need no sign-in."""
    credentials = await bearer(request)
    if credentials is None or org is None:
        return None
    principal = principal_from_claims(await decode_token(credentials.credentials), credentials.credentials, org)
    return (
        org if await platform.authz_check(subject=principal.subject, relation="member", object=f"org:{org}") else None
    )


@router.get(
    "/shares/{share_id}/presentation",
    summary="What a verifier sees: the disclosed claims, signed, with their status",
    responses=problem_responses(403, 410),
)
async def presentation(
    share_id: str,
    request: Request,
    response: Response,
    session: SystemDB,
    platform: PlatformDep,
    x_resana_org: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    await rate_check(request, response, "public_read", share_id[:24])
    share = await session.get(Share, share_id, with_for_update=True)
    if share is None or share.state != "active":
        raise Problem(410, "share-unavailable", "This share is expired or revoked")  # unknown ids look the same
    org = await _viewer_org(request, session, platform, x_resana_org)
    out = await shares.present(session, get_settings(), share, viewer_org=org)
    # A shared intermediary must not replay another organisation's disclosure or a stale link.
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization, X-Resana-Org"
    return out
