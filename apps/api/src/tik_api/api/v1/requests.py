"""Verification requests: what an organisation (or Copilot on its behalf) asks, follows and reads."""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from sqlalchemy import select

from tik_api.deps import OrgDB, PlatformDep, get_sessionmaker
from tik_api.errors import Problem, problem_responses
from tik_api.idempotency import IdempotentRoute
from tik_api.models.core import Check, CheckConsent, VerificationRequest
from tik_api.models.outcomes import CandidateNotice, Dispute, Report
from tik_api.models.people import CandidateInvite
from tik_api.models.wallet import ReportAccess
from tik_api.pagination import Cursor, Limit
from tik_api.ratelimit import check as rate_check
from tik_api.schemas.requests import (
    NoticeCreate,
    NoticeOut,
    ReaderIn,
    RequestCreate,
    RequestOut,
    RequestPage,
    RequestViewCreate,
    RequestViews,
)
from tik_api.security import ADMIN, READER, RECRUITER, VIEWER, Principal, require
from tik_api.services import disputes, report_access, request_views, requests
from tik_api.services.common import audit, get_or_404
from tik_api.settings import get_settings

router = APIRouter(tags=["requests"])
Writer = Annotated[Principal, Depends(require("tik.requests:write", *RECRUITER))]
Lister = Annotated[Principal, Depends(require("tik.requests:read", *VIEWER))]
Reader = Annotated[Principal, Depends(require("tik.reports:read", *READER))]


PinOwner = Annotated[Principal, Depends(require("tik.requests:read", *VIEWER, human_only=True))]


def _pin_org(principal: Principal) -> str:
    if not principal.is_human or not principal.org_id:
        raise Problem(403, "human-only", "Only a person may access their own views")
    return principal.org_id


@router.get(
    "/me/request-views", summary="My pinned request filters in this organisation", response_model_exclude_none=True
)
async def list_request_views(principal: PinOwner, session: OrgDB, response: Response) -> RequestViews:
    response.headers["Cache-Control"] = "private, no-store"
    return RequestViews(items=await request_views.pins(session, _pin_org(principal), principal.sub))


@router.post(
    "/me/request-views",
    status_code=201,
    summary="Pin my current verification request filters",
    responses=problem_responses(409, 422),
)
async def pin_request_view(body: RequestViewCreate, principal: PinOwner, session: OrgDB) -> dict[str, str]:
    view_id = await request_views.pin(session, _pin_org(principal), principal.sub, body)
    return {"id": view_id}


@router.delete("/me/request-views/{view_id}", status_code=204, summary="Unpin one of my request views")
async def unpin_request_view(view_id: str, principal: PinOwner, session: OrgDB) -> None:
    await request_views.unpin(session, _pin_org(principal), principal.sub, view_id)


async def _load(session: OrgDB, request_id: str) -> VerificationRequest:
    return await get_or_404(session, VerificationRequest, request_id)  # RLS: only the organisation's own


@router.post(
    "/verification-requests",
    status_code=status.HTTP_201_CREATED,
    summary="Ask for a package of checks for a candidate",
    responses=problem_responses(402, 422),
)
async def create_request(
    body: RequestCreate, principal: Writer, session: OrgDB, platform: PlatformDep, http: Request, response: Response
) -> RequestOut:
    await rate_check(http, response, "org_new", principal.org_id or "")
    request = await requests.create_request(session, platform, get_settings(), principal, body)
    out = await requests.view(session, request)
    response.headers["ETag"] = f'"{request.version}"'
    response.headers["Location"] = f"/v1/verification-requests/{request.id}"
    return out


@router.get("/verification-requests", summary="The organisation's requests")
async def list_requests(
    principal: Lister,
    session: OrgDB,
    http: Request,
    limit: Limit = 20,
    cursor: Cursor = None,
    status_: Annotated[str | None, Query(alias="status")] = None,
    package: str | None = None,
    external_ref: str | None = None,
    q: Annotated[
        str | None, Query(max_length=100, description="Words of the candidate's name, the role or the reference")
    ] = None,
    overdue: bool | None = None,
    check_status: Literal["awaiting_input", "awaiting_provider"] | None = None,
    sort: Literal["-created", "created", "due", "left", "-left"] = "-created",
) -> RequestPage:
    relation = http.state.relation
    return await requests.list_requests(
        session,
        principal,
        status_only=relation == "viewer",
        status=status_,
        package=package,
        external_ref=external_ref,
        mine_only=relation in {"hiring_manager", "viewer"} and relation not in ADMIN,
        q=q,
        overdue=overdue,
        check_status=check_status,
        sort=sort,
        limit=limit,
        cursor=cursor,
    )


async def _visible(session: OrgDB, principal: Principal, relation: str, request_id: str) -> VerificationRequest:
    request = await _load(session, request_id)
    if relation == "hiring_manager" and request.requested_by != principal.sub:
        granted = await session.scalar(
            select(ReportAccess.user_id).where(
                ReportAccess.request_id == request.id, ReportAccess.user_id == principal.sub
            )
        )
        if not granted:
            raise Problem(404, "not-found", "Not found")
    return request


@router.get(
    "/verification-requests/{request_id}",
    summary="One request: its status and each check, with the partial results already in",
)
async def get_request(
    request_id: str, principal: Lister, session: OrgDB, http: Request, response: Response
) -> RequestOut:
    request = await _visible(session, principal, http.state.relation, request_id)
    viewer = http.state.relation == "viewer"
    out = await requests.view(session, request, with_masked_contact=not viewer)
    if viewer:  # A status-only reader never receives identity, source or evidence.
        out.candidate_name = out.external_ref = out.role_title = None
        out.invite = None
        out.fit_warnings = []
        for check in out.checks:
            check.result = check.assurance_level = check.explanation = None
            check.source = check.method = check.reason_code = None
            check.params = {}
    response.headers["ETag"] = f'"{request.version}"'
    return out


@router.get(
    "/verification-requests/{request_id}/report",
    summary="The report (JSON, or PDF with Accept: application/pdf)",
    responses={**problem_responses(409, 410), 200: {"content": {"application/json": {}, "application/pdf": {}}}},
)
async def get_report(
    request_id: str,
    principal: Reader,
    session: OrgDB,
    platform: PlatformDep,
    http: Request,
    response: Response,
    version: int | None = None,
    accept: Annotated[str | None, Header()] = None,
    lang: Annotated[str, Query(pattern="^(fa|en)$")] = "fa",
) -> Any:
    request = await _load(session, request_id)
    response.headers["Cache-Control"] = "private, no-store"
    report, view = await report_access.open_report(session, principal, http.state.relation, request, version)
    if accept and "application/pdf" in accept and "application/json" not in accept:
        data = await report_access.pdf_of(
            session, platform, report, view, lang=lang, viewer=principal.name or principal.sub, org_id=request.tenant_id
        )
        return Response(
            data,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="tik-report-{request.id}-v{report.version}.pdf"',
                "Cache-Control": "private, no-store",
            },
        )
    return {
        **view,
        "watermark": {"viewer": principal.name or principal.sub, "at": datetime.now().astimezone().isoformat()},
    }


@router.get("/verification-requests/{request_id}/report/versions", summary="Report versions and why each exists")
async def report_versions(
    request_id: str, principal: Reader, session: OrgDB, http: Request
) -> dict[str, list[dict[str, Any]]]:
    request = await _load(session, request_id)
    await report_access.authorize(session, principal, http.state.relation, request)
    rows = (await session.scalars(select(Report).where(Report.request_id == request.id).order_by(Report.version))).all()
    return {
        "items": [
            {
                "version": r.version,
                "report_id": r.id,
                "reason": r.reason,
                "created_at": r.created_at,
                "delivered_at": r.delivered_at,
                "final": r.final,
            }
            for r in rows
        ]
    }


@router.get("/verification-requests/{request_id}/timeline", summary="What happened, without personal data")
async def timeline(
    request_id: str, principal: Lister, session: OrgDB, http: Request
) -> dict[str, list[dict[str, Any]]]:
    request = await _visible(session, principal, http.state.relation, request_id)
    events: list[dict[str, Any]] = [{"at": request.created_at, "event": "request.created"}]
    for invite in (
        await session.scalars(select(CandidateInvite).where(CandidateInvite.request_id == request.id))
    ).all():
        events.append({"at": invite.created_at, "event": "invite.sent", "channel": invite.channel})
        if invite.opened_at:
            events.append({"at": invite.opened_at, "event": "invite.opened"})
    for consent in (await session.scalars(select(CheckConsent).where(CheckConsent.request_id == request.id))).all():
        events.append({"at": consent.granted_at, "event": "consent.granted", "checks": len(consent.check_ids)})
        if consent.revoked_at:
            events.append({"at": consent.revoked_at, "event": "consent.revoked", "by": consent.revoked_by})
    for check in (await session.scalars(select(Check).where(Check.request_id == request.id))).all():
        if check.started_at:
            events.append({"at": check.started_at, "event": "check.started", "type": check.type})
        if check.completed_at:
            events.append({"at": check.completed_at, "event": "check.completed", "type": check.type})
    for report in (await session.scalars(select(Report).where(Report.request_id == request.id))).all():
        events.append(
            {"at": report.created_at, "event": "report.version", "version": report.version, "reason": report.reason}
        )
    for dispute in (await session.scalars(select(Dispute).where(Dispute.request_id == request.id))).all():
        events.append({"at": dispute.created_at, "event": "dispute.opened"})
        if dispute.closed_at:
            events.append({"at": dispute.closed_at, "event": f"dispute.{dispute.status}"})
    for notice in (
        await session.scalars(select(CandidateNotice).where(CandidateNotice.request_id == request.id))
    ).all():
        events.append({"at": notice.sent_at, "event": "notice.sent"})
        if notice.responded_at:
            events.append({"at": notice.responded_at, "event": "notice.responded"})
    if http.state.relation == "viewer":
        events = [{"at": event["at"], "event": event["event"]} for event in events]
    return {"items": sorted(events, key=lambda e: e["at"])}


@router.post(
    "/verification-requests/{request_id}/cancel", summary="Cancel a request (running checks finish, the rest stops)"
)
async def cancel_request(request_id: str, principal: Writer, session: OrgDB) -> RequestOut:
    request = await _load(session, request_id)
    await requests.cancel_request(session, request, principal.sub)
    return await requests.view(session, request)


@router.post(
    "/verification-requests/{request_id}/remind", status_code=202, summary="Remind the candidate (once per 24 hours)"
)
async def remind(
    request_id: str,
    principal: Writer,
    session: OrgDB,
    platform: PlatformDep,
    check_id: Annotated[
        str | None,
        Query(min_length=1, max_length=40, description="Send a correction link for one consented, incomplete check"),
    ] = None,
) -> dict[str, str]:
    request = await session.get(VerificationRequest, request_id, with_for_update=True)
    if request is None:
        raise Problem(404, "not-found", "Not found")
    await requests.remind(session, platform, get_settings(), request, principal.sub, check_id=check_id)
    return {"status": "sent"}


_notices = APIRouter(route_class=IdempotentRoute)


@_notices.post(
    "/verification-requests/{request_id}/candidate-notices",
    status_code=201,
    summary="Tell the candidate before a negative decision and give time to explain",
)
async def create_notice(
    request_id: str, body: NoticeCreate, principal: Writer, session: OrgDB, platform: PlatformDep, http: Request
) -> NoticeOut:
    request = await _load(session, request_id)
    org = await requests.org_settings(session, request.tenant_id)
    notice = await disputes.send_notice(
        session, platform, get_settings(), request, principal, body, org.candidate_notice_days, get_sessionmaker(http)
    )
    return NoticeOut(
        id=notice.id,
        request_id=request.id,
        check_ids=notice.check_ids,
        sent_at=notice.sent_at,
        response_due_at=notice.response_due_at,
        status="sent",
    )


router.include_router(_notices)


@router.post(
    "/verification-requests/{request_id}/readers",
    status_code=204,
    summary="Let a team member read this candidate's report (tik_report_reader)",
)
async def add_reader(
    request_id: str, body: ReaderIn, principal: Writer, session: OrgDB, platform: PlatformDep
) -> Response:
    request = await _load(session, request_id)
    if await session.get(ReportAccess, (request.id, body.user_id)) is None:
        session.add(ReportAccess(request_id=request.id, user_id=body.user_id, tenant_id=request.tenant_id))
    try:
        await platform.authz_write(
            subject=f"user:{body.user_id}", relation="tik_report_reader", object=f"tik_request:{request.id}"
        )
    except Problem:
        pass  # the relation also lives here; Core's copy is a mirror for other products
    audit(session, tenant_id=request.tenant_id, actor=principal.sub, action="report.reader.add", target=request.id)
    return Response(status_code=204)


@router.delete(
    "/verification-requests/{request_id}/readers/{user_id}",
    status_code=204,
    summary="Withdraw a team member's access to this report",
)
async def remove_reader(request_id: str, user_id: str, principal: Writer, session: OrgDB) -> Response:
    request = await _load(session, request_id)
    row = await session.get(ReportAccess, (request.id, user_id))
    if row is not None and user_id != request.requested_by:
        await session.delete(row)
    audit(session, tenant_id=request.tenant_id, actor=principal.sub, action="report.reader.remove", target=request.id)
    return Response(status_code=204)
