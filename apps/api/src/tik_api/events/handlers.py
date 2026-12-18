"""Consumers of Core's events and of Tik's own ``tik.check.completed`` (spec §9 "consumed events").

Each handler runs in the same transaction that records the CloudEvent id in ``processed_events``, so
a redelivered event changes nothing twice. Handlers read only ids from the event and fetch what they
need from the database.
"""

from typing import Any

import structlog
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api.db import system_session  # noqa: F401 - documents the session handlers run in
from tik_api.domain.statuses import CheckStatus, ReferenceStatus
from tik_api.models.core import Check, Upload, VerificationRequest
from tik_api.models.outcomes import Report
from tik_api.models.people import CandidateInvite, EmploymentConfirmation, Referee
from tik_api.models.wallet import ReportAccess, RequestView
from tik_api.platform import Platform
from tik_api.services import consents, dsr, lifecycle, messaging, request_views, wallet
from tik_api.settings import get_settings

log = structlog.get_logger()
PRODUCT = "tik"

type Event = dict[str, Any]


def _data(event: Event) -> dict[str, Any]:
    data = event.get("data")
    return data if isinstance(data, dict) else {}


async def consent_revoked(session: AsyncSession, platform: Platform, event: Event) -> None:
    data = _data(event)
    if data.get("product") not in {None, PRODUCT} or not data.get("grant_id"):
        return
    changed = await consents.revoke_by_grant(session, str(data["grant_id"]))
    log.info("consent_revoked_by_core", grant_id=data["grant_id"], consents=changed)


async def dsr_requested(session: AsyncSession, platform: Platform, event: Event) -> None:
    await dsr.handle_request(session, platform, _data(event))


async def user_deleted(session: AsyncSession, platform: Platform, event: Event) -> None:
    user_id = _data(event).get("user_id")
    if user_id:
        await dsr.delete_for(session, platform, str(user_id))


async def file_scanned(session: AsyncSession, platform: Platform, event: Event) -> None:
    data = _data(event)
    upload = await session.get(Upload, str(data.get("file_id", "")))
    if upload is None:
        return
    status = str(data.get("scan_status") or "")
    upload.scan = {"clean": "clean", "infected": "infected"}.get(status, upload.scan)
    if upload.scan == "infected" and upload.deleted_at is None:
        await platform.delete_file(upload.id)
        from tik_api import clock

        upload.deleted_at = clock.now()


async def document_parsed(session: AsyncSession, platform: Platform, event: Event) -> None:
    # parsing is requested by the worker when it runs a check; the answer comes back synchronously, so
    # the event only confirms it: nothing is stored from it
    log.info("document_parsed", file_id=_data(event).get("file_id"), status=_data(event).get("status"))


async def document_rendered(session: AsyncSession, platform: Platform, event: Event) -> None:
    file_id = str(_data(event).get("file_id", ""))
    report = await session.scalar(select(Report).where(Report.render_job_id == file_id))
    if report is not None:
        report.file_key = file_id  # the PDF of this version


async def entitlement_changed(session: AsyncSession, platform: Platform, event: Event) -> None:
    # entitlements are read live from Core on each request; no cache to refresh
    log.info("entitlement_changed", org_id=_data(event).get("org_id"))


async def member_removed(session: AsyncSession, platform: Platform, event: Event) -> None:
    data = _data(event)
    org_id, user_id = data.get("org_id"), data.get("user_id")
    if org_id and user_id:  # the report relation goes with the membership, at once
        await request_views.lock_owner(session, str(user_id))
        await session.execute(
            delete(RequestView).where(RequestView.tenant_id == str(org_id), RequestView.user_id == str(user_id))
        )
        await session.execute(
            delete(ReportAccess).where(ReportAccess.tenant_id == str(org_id), ReportAccess.user_id == str(user_id))
        )


async def message_failed(session: AsyncSession, platform: Platform, event: Event) -> None:
    """A message could not be delivered: the referee, the HR contact or the candidate's invite is
    marked bounced and the person who can fix the contact is asked for another (spec §3)."""
    data = _data(event)
    if data.get("product") not in {None, PRODUCT}:
        return
    message_id = str(data.get("message_id", ""))
    settings = get_settings()
    referee = await session.scalar(select(Referee).where(Referee.message_id == message_id))
    if referee is not None and referee.status == ReferenceStatus.INVITED.value:
        referee.status, referee.token_hash = ReferenceStatus.BOUNCED.value, None
        request = await session.get(VerificationRequest, referee.request_id)
        if request and request.subject_id:
            from tik_api.models.core import Subject

            subject = await session.get(Subject, request.subject_id)
            if subject:
                await messaging.notify_user(
                    platform,
                    user_id=subject.user_id,
                    kind="tik.referee_bounced",
                    title_fa="پیام به یک معرف نرسید",
                    title_en="A referee could not be reached",
                    body_fa="راه تماس دیگری برای ایشان وارد کنید.",
                    body_en="Please enter another way to reach them.",
                    link=messaging.portal_link(settings, "/c"),
                    key=f"bounce:{referee.id}",
                )
        return
    invite = await session.scalar(select(CandidateInvite).where(CandidateInvite.message_id == message_id))
    if invite is not None and invite.status in {"sent", "opened"}:
        invite.status = "bounced"
        request = await session.get(VerificationRequest, invite.request_id)
        if request is not None:
            await messaging.notify_user(
                platform,
                user_id=request.requested_by,
                kind="tik.invite_bounced",
                title_fa="دعوت‌نامه به متقاضی نرسید",
                title_en="The candidate's invite was not delivered",
                body_fa="راه تماس دیگری را در درخواست جدید وارد کنید.",
                body_en="Create the request again with another contact.",
                link=messaging.web_link(settings, f"/requests/{request.id}"),
                org_id=request.tenant_id,
                key=f"bounce:{invite.id}",
            )
        return
    confirmation = await session.scalar(
        select(EmploymentConfirmation).where(EmploymentConfirmation.message_id == message_id)
    )
    if confirmation is not None and confirmation.status in {"sent", "opened"}:
        confirmation.status = "expired"  # the HR address does not work: a person finds another contact
        from tik_api.services import checks as check_service

        check = await session.get(Check, confirmation.check_id)
        if check is not None and check.status == "in_progress":
            lifecycle.set_check_status(check, CheckStatus.MANUAL_REVIEW)
            session.add(
                check_service.new_ops_task(
                    "hr_contact_discovery", check=check, tenant_id=check.tenant_id, context={"reason": "bounced"}
                )
            )


async def org_closed(session: AsyncSession, platform: Platform, event: Event) -> None:
    """Core closed an organisation: its open requests stop, nobody reads its reports any more, and Core already
    answers 404 for it. What it asked stays until the retention table removes it."""
    org_id = str(_data(event).get("org_id") or "")
    if not org_id or org_id == "personal":
        return
    for request in (
        await session.scalars(
            select(VerificationRequest).where(VerificationRequest.tenant_id == org_id).with_for_update()
        )
    ).all():
        if request.status in {"awaiting_consent", "in_progress"}:
            from tik_api.services import requests as request_service

            await request_service.cancel_request(session, request, "system")
    await session.execute(delete(RequestView).where(RequestView.tenant_id == org_id))
    await session.execute(delete(ReportAccess).where(ReportAccess.tenant_id == org_id))
    log.info("org_closed", org_id=org_id)


async def product_installed(session: AsyncSession, platform: Platform, event: Event) -> None:
    log.info("product_installed", org_id=_data(event).get("org_id"), product=_data(event).get("product"))


async def product_uninstalled(session: AsyncSession, platform: Platform, event: Event) -> None:
    """Tik is uninstalled for an organisation: Core refuses this product's service token for it from its next call,
    so nothing runs for it; its data stays, paused, until it installs Tik again or closes."""
    if _data(event).get("product") == PRODUCT:
        log.warning("product_uninstalled", org_id=_data(event).get("org_id"))


async def check_completed(session: AsyncSession, platform: Platform, event: Event) -> None:
    """Safety net for the request and the wallet: the same work ``complete_check`` did in its own
    transaction, repeated idempotently (spec §9: «به‌روزرسانی درخواست و ساخت نسخه‌ی گزارش»)."""
    check = await session.get(Check, str(_data(event).get("check_id", "")))
    if check is None:
        return
    request = await session.get(VerificationRequest, check.request_id)
    if request is None:
        return
    await lifecycle.recompute_request(session, request)
    if request.tenant_id == "personal" and check.result == "verified":
        await wallet.issue_from_check(session, check)


HANDLERS = {
    "core.consent.revoked": consent_revoked,
    "core.dsr.requested": dsr_requested,
    "core.user.deleted": user_deleted,
    "core.file.scanned": file_scanned,
    "core.document.parsed": document_parsed,
    "core.document.rendered": document_rendered,
    "core.entitlement.changed": entitlement_changed,
    "core.org.closed": org_closed,
    "core.product.installed": product_installed,
    "core.product.uninstalled": product_uninstalled,
    "core.member.removed": member_removed,
    "core.message.failed": message_failed,
    "tik.check.completed": check_completed,
}
TOPICS = [
    "core.consent",
    "core.dsr",
    "core.user",
    "core.file",
    "core.document",
    "core.entitlement",
    "core.member",
    "core.message",
    "core.org",
    "core.product",
    "tik.check",
]
