"""Verification requests from an organisation: create, list, cancel, remind (spec §3, §6)."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import and_, false, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain import checktypes
from tik_api.domain.calendar import add_business_days
from tik_api.domain.statuses import CHECK_FINAL, CheckStatus, RequestStatus
from tik_api.domain.tokens import hash_token, new_token
from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.listing import contains, listing
from tik_api.models.core import PERSONAL, Check, CheckConsent, Package, VerificationRequest
from tik_api.models.people import CandidateInvite
from tik_api.models.wallet import OrgSettings, ReportAccess
from tik_api.platform import Platform
from tik_api.schemas.requests import (
    CandidateIn,
    CheckOut,
    InviteOut,
    RequestCreate,
    RequestOut,
    RequestPage,
    RequestSummary,
)
from tik_api.security import Principal
from tik_api.services import lifecycle, messaging, providers
from tik_api.services.common import (
    audit,
    default_channel,
    hmac_of,
    jalali_month,
    normalize_contact,
    seal,
    unseal,
)
from tik_api.settings import Settings

log = structlog.get_logger()
_ = jalali_month


async def org_settings(session: AsyncSession, org_id: str) -> OrgSettings:
    row = await session.get(OrgSettings, org_id)
    if row is None:
        row = OrgSettings(org_id=org_id, tenant_id=org_id)
        session.add(row)
        await session.flush()
    return row


def wishes_of_package(package: Package) -> list[dict[str, Any]]:
    return [dict(item) for item in package.checks]


def estimate(wishes: list[dict[str, Any]], package: Package | None) -> int:
    if package is not None:
        return int(package.price)
    return sum(checktypes.unit_price(str(w["type"])) * int(w.get("count", 1)) for w in wishes)


async def checks_used_this_month(session: AsyncSession, org_id: str) -> int:
    start = clock.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return int(
        await session.scalar(
            select(func.count()).select_from(Check).where(Check.tenant_id == org_id, Check.billed_at >= start)
        )
        or 0
    )


async def ensure_credit(
    session: AsyncSession, platform: Platform, org_id: str, settings_row: OrgSettings, units: int
) -> None:
    """Prepaid organisations cannot start more checks than their plan includes (invoice mode has no cap)."""
    if settings_row.billing_mode != "prepaid":
        return
    included = (await platform.entitlements(org_id)).limit("checks_included", default=-1)
    if included >= 0 and await checks_used_this_month(session, org_id) + units > included:
        raise Problem(
            402, "insufficient-credit", "Not enough credit for this request", included=included, requested=units
        )


def build_checks(request: VerificationRequest, wishes: list[dict[str, Any]], manager_required: bool) -> list[Check]:
    rows: list[Check] = []
    for wish in wishes:
        kind = str(wish["type"])
        for index in range(int(wish.get("count", 1))):
            params: dict[str, Any] = {"slot": index + 1}
            if kind == "reference":
                params["min_referees"] = int(wish.get("min_referees", 2))
                params["require_manager"] = bool(wish.get("require_manager")) or manager_required
            rows.append(
                Check(
                    id=new_id("chk"),
                    tenant_id=request.tenant_id,
                    request_id=request.id,
                    type=kind,
                    status=CheckStatus.PENDING_CONSENT.value,
                    params=params,
                    price=checktypes.unit_price(kind),
                    environment="sandbox" if request.test_mode else "production",
                )
            )
    return rows


def candidate_blob(candidate: CandidateIn) -> tuple[str, str, list[tuple[str, str]]]:
    """``(sealed-later json, primary hmac, [(kind, value)...])`` for the contact the employer gave."""
    contacts: list[tuple[str, str]] = []
    for raw in (candidate.mobile, candidate.email):
        if raw:
            found = normalize_contact(raw)
            if found is None:
                raise Problem(422, "invalid-contact", "The contact is not valid", detail=None)
            contacts.append(found)
    if not contacts:
        raise Problem(422, "invalid-contact", "The contact is not valid")
    blob = json.dumps({"name": candidate.name, **{kind: value for kind, value in contacts}}, ensure_ascii=False)
    return blob, hmac_of(contacts[0][0], contacts[0][1]), contacts


async def send_invites(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    request: VerificationRequest,
    contacts: list[tuple[str, str]],
    org_name: str,
    org_settings_row: OrgSettings,
    *,
    resend: bool = False,
    correction_id: str | None = None,
) -> list[CandidateInvite]:
    """One invite per usable channel; the token exists only in the message, its hash in the database."""
    types = list((await session.scalars(select(Check.type).where(Check.request_id == request.id))).all())
    expires = request.invite_expires_at or clock.now() + timedelta(days=org_settings_row.invite_expiry_days)
    invites: list[CandidateInvite] = []
    allowed = set(org_settings_row.invite_channels or ["sms", "email"])
    for kind, value in contacts:
        channel = default_channel(kind)
        if channel not in allowed:
            continue
        token = new_token()
        invite = CandidateInvite(
            id=new_id("inv"),
            tenant_id=request.tenant_id,
            request_id=request.id,
            channel=channel,
            contact_enc=seal(request.tenant_id, value),
            token_hash=hash_token(token),
            expires_at=expires,
            status="sent",
            last_sent_at=clock.now(),
        )
        session.add(invite)
        path = f"/c/{token}"
        if correction_id:
            path += f"/checks/{correction_id}?correction=1"
        link = messaging.portal_link(settings, path, lang=request.locale)
        names_fa, names_en = messaging.check_names(types, "fa"), messaging.check_names(types, "en")
        invite.message_id = await messaging.send_to_contact(
            platform,
            kind=kind,
            value=value,
            channel=channel,
            link=link,
            lang=request.locale,
            subject_fa=f"{org_name} · تکمیل مدارک"
            if correction_id
            else f"{org_name}: درخواست بررسی مدارک با اجازه‌ی شما",
            subject_en=f"{org_name} · Complete your evidence"
            if correction_id
            else f"{org_name}: a verification request needing your consent",
            email_body_fa="برای تکمیل یا اصلاح یک مورد وارد تیک شوید. مدارک را فقط در تیک بارگذاری کنید."
            if correction_id
            else (
                f"سازمان «{org_name}» برای ادامه‌ی فرایند استخدام، این موارد را درخواست کرده است: {names_fa}.\n"
                "هیچ چکی بدون رضایت جداگانه‌ی شما اجرا نمی‌شود و می‌توانید هر مورد را رد کنید."
            ),
            email_body_en="Sign in to complete or correct one check. Upload documents in Tik only."
            if correction_id
            else (
                f"“{org_name}” asks for these checks as part of a hiring process: {names_en}.\n"
                "No check runs without your separate consent and you can decline any of them."
            ),
            org_id=None,
            key=f"invite:{invite.id}" + (":again" if resend else ""),
        )
        invites.append(invite)
    return invites


async def create_request(
    session: AsyncSession, platform: Platform, settings: Settings, principal: Principal, body: RequestCreate
) -> VerificationRequest:
    org_id = principal.org_id or ""
    if body.purpose is None:
        raise Problem(422, "purpose-required", "A purpose is required")
    row_settings = await org_settings(session, org_id)
    package: Package | None = None
    if body.package_id:
        package = await session.get(Package, body.package_id)
        if package is None or package.status != "active":
            raise Problem(404, "unknown-package", "Unknown package")
        wishes = wishes_of_package(package)
    else:
        wishes = [w.model_dump() for w in body.checks or []]
    types = [str(w["type"]) for w in wishes]
    await providers.require_checks(session, settings, types)
    units = sum(int(w.get("count", 1)) for w in wishes)
    blob, primary, contacts = candidate_blob(body.candidate)
    await ensure_credit(session, platform, org_id, row_settings, units)
    now = clock.now()
    sla = package.sla_days if package else max(checktypes.spec_of(t).sla_days for t in types)
    request = VerificationRequest(
        id=new_id("vrq"),
        tenant_id=org_id,
        requested_by=principal.sub,
        package_id=package.id if package else None,
        purpose=body.purpose,
        role_title=body.role_title,
        status=RequestStatus.AWAITING_CONSENT.value,
        due_at=add_business_days(now, sla, await _holidays(platform, now)),
        external_ref=body.external_ref,
        source="agent" if principal.is_agent else "employer",
        locale=body.locale,
        candidate_name=body.candidate.name,
        candidate_contact_enc=seal(org_id, blob),
        candidate_contact_hmac=primary,
        price_estimate=estimate(wishes, package),
        test_mode=row_settings.test_mode,
        invite_expires_at=now + timedelta(days=row_settings.invite_expiry_days),
        fit_warnings=checktypes.fit_warnings(body.purpose, body.role_title, types),
        retention_until=now + timedelta(days=30 * row_settings.reference_retention_months),
    )
    session.add(request)
    try:
        await session.flush()
    except IntegrityError as exc:  # the unique (tenant, external_ref) index
        raise Problem(409, "duplicate-external-ref", "external_ref already used") from exc
    session.add_all(build_checks(request, wishes, row_settings.require_manager_reference))
    session.add(ReportAccess(request_id=request.id, user_id=principal.sub, tenant_id=org_id))
    await session.flush()
    org_name = (await platform.org_profile(org_id)).get("name") or org_id
    await send_invites(session, platform, settings, request, contacts, str(org_name), row_settings)
    consented, total = await lifecycle.counts(session, request.id)
    lifecycle.emit_request_status(session, request, consented, total)
    audit(
        session,
        tenant_id=org_id,
        actor=principal.sub,
        agent=principal.agent,
        action="request.create",
        target=request.id,
        details={"checks": types, "package": request.package_id},
    )
    return request


async def _holidays(platform: Platform, now: datetime) -> list[Any]:
    try:
        return list(await platform.holidays(year=now.year))
    except Problem:
        return []


def _masked_contact(request: VerificationRequest) -> str | None:
    if not request.candidate_contact_enc:
        return None
    try:
        data = json.loads(unseal(request.tenant_id, request.candidate_contact_enc))
    except ValueError, KeyError:
        return None
    for kind in ("mobile", "email"):
        if data.get(kind):
            return messaging.mask_contact(kind, str(data[kind]))
    return None


async def view(session: AsyncSession, request: VerificationRequest, *, with_masked_contact: bool = True) -> RequestOut:
    from tik_api.services.reports import reference_progress

    checks = list(
        (await session.scalars(select(Check).where(Check.request_id == request.id).order_by(Check.created_at))).all()
    )
    invites = list(
        (await session.scalars(select(CandidateInvite).where(CandidateInvite.request_id == request.id))).all()
    )
    out_checks: list[CheckOut] = []
    for check in checks:
        item = CheckOut.model_validate(check)
        if check.type == "reference":
            item.completed_count, item.total_count = await reference_progress(session, check)
        if check.status not in {"completed", "disputed"}:
            item.result = item.assurance_level = None  # a result is shown only once the check is complete
        out_checks.append(item)
    consented, total = await lifecycle.counts(session, request.id)
    from tik_api.models.outcomes import Dispute

    disputes_open = int(
        await session.scalar(
            select(func.count())
            .select_from(Dispute)
            .where(Dispute.request_id == request.id, Dispute.status.in_(("open", "under_review")))
        )
        or 0
    )
    return RequestOut(
        id=request.id,
        status=request.status,
        purpose=request.purpose,
        role_title=request.role_title,
        package_id=request.package_id,
        external_ref=request.external_ref,
        candidate_name=request.candidate_name,
        candidate_contact=_masked_contact(request) if with_masked_contact else None,
        checks=out_checks,
        invite=InviteOut(
            channels=sorted({i.channel for i in invites}),
            expires_at=request.invite_expires_at,
            status=max(invites, key=lambda i: i.created_at).status if invites else None,
        )
        if invites
        else None,
        price_estimate={"amount": request.price_estimate, "currency": "IRR"},
        fit_warnings=request.fit_warnings,
        test_mode=request.test_mode,
        consented_checks=consented,
        total_checks=total,
        disputes_open=disputes_open,
        due_at=request.due_at,
        created_at=request.created_at,
        delivered_at=request.delivered_at,
        version=request.version,
    )


async def list_requests(
    session: AsyncSession,
    principal: Principal,
    *,
    status: str | None,
    package: str | None,
    external_ref: str | None,
    mine_only: bool,
    status_only: bool = False,
    limit: int,
    cursor: str | None,
    q: str | None = None,
    overdue: bool | None = None,
    check_status: str | None = None,
    sort: str = "-created",
) -> RequestPage:
    now = clock.now()
    searchable = (
        (VerificationRequest.id,)
        if status_only
        else (VerificationRequest.candidate_name, VerificationRequest.role_title, VerificationRequest.external_ref)
    )
    stmt = select(VerificationRequest).where(
        VerificationRequest.tenant_id == principal.org_id,
        *contains(q, *searchable),
    )
    if check_status is not None:
        stmt = stmt.where(
            select(Check.id).where(Check.request_id == VerificationRequest.id, Check.status == check_status).exists()
        )
    if overdue is not None:
        late = and_(
            VerificationRequest.due_at.is_not(None),
            VerificationRequest.due_at < now,
            VerificationRequest.status.in_(["awaiting_consent", "in_progress"]),
        )
        stmt = stmt.where(late if overdue else ~late)
    if package:
        stmt = stmt.where(VerificationRequest.package_id == package)
    if external_ref:
        stmt = stmt.where(false() if status_only else VerificationRequest.external_ref == external_ref)
    if mine_only:  # a hiring manager sees only the candidates they asked about
        stmt = stmt.where(
            or_(
                VerificationRequest.requested_by == principal.sub,
                VerificationRequest.id.in_(
                    select(ReportAccess.request_id).where(ReportAccess.user_id == principal.sub)
                ),
            )
        )
    # how many of the hits are in each state: the strip above the list counts the whole stock
    states = stmt.with_only_columns(VerificationRequest.status, func.count()).group_by(VerificationRequest.status)
    by_status = {state: n for state, n in await session.execute(states)}
    if status:
        stmt = stmt.where(VerificationRequest.status == status)
    left = (
        select(func.count())
        .where(Check.request_id == VerificationRequest.id, Check.status.not_in([s.value for s in CHECK_FINAL]))
        .scalar_subquery()
    )
    page = await listing(
        session,
        stmt,
        sorts={
            "created": VerificationRequest.created_at,
            "due": func.coalesce(VerificationRequest.due_at, datetime(2199, 1, 1, tzinfo=UTC)),
            "left": left,
        },
        sort=sort,
        id_=VerificationRequest.id,
        limit=limit,
        cursor=cursor,
    )
    rows = page.rows
    out: list[RequestSummary] = []
    by_request: dict[str, list[CheckStatus]] = {request.id: [] for request in rows}
    for request_id, state in await session.execute(
        select(Check.request_id, Check.status).where(Check.request_id.in_(list(by_request)))
    ):
        by_request[request_id].append(CheckStatus(state))
    for request in rows:
        statuses = by_request[request.id]
        consented = sum(s in lifecycle.CONSENTED_FAMILY for s in statuses)
        out.append(
            RequestSummary(
                id=request.id,
                status=request.status,
                purpose=request.purpose,
                role_title=None if status_only else request.role_title,
                package_id=request.package_id,
                external_ref=None if status_only else request.external_ref,
                candidate_name=None if status_only else request.candidate_name,
                consented_checks=consented,
                awaiting_input=statuses.count(CheckStatus.AWAITING_INPUT),
                awaiting_provider=statuses.count(CheckStatus.AWAITING_PROVIDER),
                completed_checks=sum(s in CHECK_FINAL and s in lifecycle.CONSENTED_FAMILY for s in statuses),
                total_checks=len(statuses),
                due_at=request.due_at,
                overdue=bool(
                    request.due_at and request.due_at < now and request.status in {"awaiting_consent", "in_progress"}
                ),
                created_at=request.created_at,
            )
        )
    return RequestPage(items=out, next_cursor=page.next_cursor, total=page.total, by_status=by_status)


async def cancel_request(session: AsyncSession, request: VerificationRequest, actor: str) -> None:
    """Cancel before work starts at no cost; a check already running at a provider finishes (and is
    billed), the rest stops (spec §3 "cancel")."""
    if RequestStatus(request.status) in {RequestStatus.CANCELLED, RequestStatus.EXPIRED, RequestStatus.DELIVERED}:
        raise Problem(
            409, "invalid-transition", "Not allowed in the current status", detail=f"{request.status} → cancelled"
        )
    for check in (await session.scalars(select(Check).where(Check.request_id == request.id).with_for_update())).all():
        if CheckStatus(check.status) in {CheckStatus.IN_PROGRESS}:
            continue
        if CheckStatus(check.status) not in CHECK_FINAL:
            await lifecycle.cancel_check_work(session, check)
    from tik_api.models.people import CandidateInvite as Invite

    for invite in (
        await session.scalars(
            select(Invite).where(Invite.request_id == request.id, Invite.status.in_(("sent", "opened")))
        )
    ).all():
        invite.status = "expired"
    await lifecycle.set_request_status(session, request, RequestStatus.CANCELLED, "cancelled_by_requester")
    audit(session, tenant_id=request.tenant_id, actor=actor, action="request.cancel", target=request.id)


async def remind(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    request: VerificationRequest,
    actor: str,
    *,
    check_id: str | None = None,
) -> None:
    """A manual reminder to the candidate, at most once per 24 hours; the old link stops working."""
    if check_id is not None:
        target = await session.scalar(
            select(Check).where(Check.request_id == request.id, Check.id == check_id).with_for_update()
        )
        if target is None:
            raise Problem(404, "not-found", "Not found")
        if (
            target.status != CheckStatus.AWAITING_INPUT
            or target.type not in {"degree", "identity", "employment", "certificate"}
            or target.inputs_complete
        ):
            raise Problem(409, "invalid-transition", "This check does not need input")
        consent = await session.get(CheckConsent, target.consent_id) if target.consent_id else None
        if (
            not consent
            or consent.revoked_at
            or consent.grant_revoke_pending
            or consent.request_id != request.id
            or check_id not in consent.check_ids
        ):
            raise Problem(403, "consent-required", "An active consent is required")
        kinds = [target.type]
    else:
        kinds = list(await session.scalars(select(Check.type).where(Check.request_id == request.id)))
    await providers.require_checks(session, settings, kinds)
    now = clock.now()
    if RequestStatus(request.status) not in {RequestStatus.AWAITING_CONSENT, RequestStatus.IN_PROGRESS}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    if request.last_reminder_at and now - request.last_reminder_at < timedelta(hours=24):
        raise Problem(
            429,
            "reminder-too-soon",
            "A manual reminder is allowed once per 24 hours",
            retry_after=int((timedelta(hours=24) - (now - request.last_reminder_at)).total_seconds()),
        )
    contact = (
        json.loads(unseal(request.tenant_id, request.candidate_contact_enc or "{}"))
        if request.candidate_contact_enc
        else {}
    )
    contacts = [(k, str(contact[k])) for k in ("mobile", "email") if contact.get(k)]
    for invite in (
        await session.scalars(
            select(CandidateInvite).where(
                CandidateInvite.request_id == request.id, CandidateInvite.status.in_(("sent", "opened"))
            )
        )
    ).all():
        invite.status = "expired"
    org_name = (await platform.org_profile(request.tenant_id)).get("name") or request.tenant_id
    request.invite_expires_at = max(request.invite_expires_at or now, now + timedelta(days=1))
    row_settings = await org_settings(session, request.tenant_id)
    sent = await send_invites(
        session, platform, settings, request, contacts, str(org_name), row_settings, resend=True, correction_id=check_id
    )
    if not any(invite.message_id for invite in sent):
        # nothing went out: undo it all, so the earlier link still works and the person can try again now
        raise Problem(503, "upstream-unavailable", "The reminder could not be sent")
    request.last_reminder_at = now
    audit(
        session,
        tenant_id=request.tenant_id,
        actor=actor,
        action="request.remind",
        target=request.id,
        details={"correction_check_id": check_id} if check_id else {},
    )


def is_personal(request: VerificationRequest) -> bool:
    return request.tenant_id == PERSONAL
