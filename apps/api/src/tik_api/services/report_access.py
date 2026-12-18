"""Who may open a report, and the report document itself (spec §3 "access to the report")."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain import report_html
from tik_api.domain.statuses import RequestStatus
from tik_api.errors import Problem
from tik_api.models.core import Check, CheckConsent, VerificationRequest
from tik_api.models.outcomes import Report
from tik_api.models.wallet import ReportAccess
from tik_api.platform import Platform
from tik_api.security import ADMIN, Principal
from tik_api.services import lifecycle, reports, requests
from tik_api.services.common import audit
from tik_api.services.reports import subject_names


async def authorize(session: AsyncSession, principal: Principal, relation: str, request: VerificationRequest) -> None:
    """Members of the organisation with the report relation: the requester and admins by default, the
    whole team when the organisation says so; a hiring manager only for candidates they were given."""
    org = await requests.org_settings(session, request.tenant_id)
    mine = request.requested_by == principal.sub or await session.scalar(
        select(ReportAccess.user_id).where(ReportAccess.request_id == request.id, ReportAccess.user_id == principal.sub)
    )
    if relation in ADMIN:
        return
    if relation == "recruiter" and (org.report_access == "team" or mine):
        return
    if relation == "hiring_manager" and mine:
        return
    raise Problem(403, "forbidden", "Not allowed", required_relation="tik_report_reader")


async def active_consents(session: AsyncSession, request_id: str) -> tuple[int, int]:
    rows = (await session.scalars(select(CheckConsent).where(CheckConsent.request_id == request_id))).all()
    return len([c for c in rows if c.revoked_at is None]), len(rows)


async def overlay_live_state(session: AsyncSession, view: dict[str, Any]) -> None:
    """A check under dispute shows «under dispute review» in every copy until it is decided, without
    waiting for a new version."""
    live = {
        c.id: c.status
        for c in (await session.scalars(select(Check).where(Check.request_id == view["request_id"]))).all()
    }
    for section in view["sections"]:
        if live.get(section.get("check_id")) == "disputed":
            section["status"] = "disputed"
            section["note"] = {"fa": "در حال بررسی اعتراض", "en": "Under dispute review"}


def report_view(report: Report, subject: dict[str, Any], *, candidate: bool = False) -> dict[str, Any]:
    return {
        "request_id": report.request_id,
        "report_id": report.id,
        "version": report.version,
        "reason": report.reason,
        "final": report.final,
        "generated_at": report.created_at,
        "subject": report.subject or subject,
        "sections": report.candidate_sections if candidate else report.sections,
        "summary": None if candidate else report.summary,
        "candidate_notes": report.candidate_notes,
        "disputes_open": report.disputes_open,
        "candidate_copy_at": report.candidate_copy_at,
    }


async def open_report(
    session: AsyncSession, principal: Principal, relation: str, request: VerificationRequest, version: int | None
) -> tuple[Report, dict[str, Any]]:
    await authorize(session, principal, relation, request)
    active, total = await active_consents(session, request.id)
    if total and not active:
        raise Problem(410, "consent-revoked", "Consent for this was revoked")
    stmt = select(Report).where(Report.request_id == request.id)
    stmt = stmt.where(Report.version == version) if version else stmt.order_by(Report.version.desc())
    report = await session.scalar(stmt.limit(1))
    if report is None:
        checks = (await session.scalars(select(Check).where(Check.request_id == request.id))).all()
        raise Problem(
            409,
            "report-not-ready",
            "The final report is not ready yet",
            checks=[{"id": c.id, "type": c.type, "status": c.status} for c in checks],
        )
    now = clock.now()
    if report.delivered_at is None:
        report.delivered_at = now
        if RequestStatus(request.status) is RequestStatus.REPORT_READY:
            await lifecycle.set_request_status(session, request, RequestStatus.DELIVERED)
    audit(
        session,
        tenant_id=request.tenant_id,
        actor=principal.sub,
        agent=principal.agent,
        action="report.open",
        target=report.id,
        details={"version": report.version},
    )
    view = report_view(report, await subject_names(session, request))
    view["summary"] = await reports.reference_summary_view(
        session, request.id
    )  # always the latest, not the copy of that version
    await overlay_live_state(session, view)
    return report, view


async def pdf_of(
    session: AsyncSession,
    platform: Platform,
    report: Report,
    view: dict[str, Any],
    *,
    lang: str,
    viewer: str | None,
    org_id: str | None,
) -> bytes:
    """The PDF of a report version, rendered once by Core and kept as long as the report is."""
    if report.file_key is None:
        html = report_html.render(
            {**view, "sections": view["sections"]}, lang=lang, viewer=None, generated_at=clock.now()
        )
        rendered = await platform.render_document(
            title=f"tik-report-{report.request_id}-v{report.version}",
            html=html,
            org_id=org_id,
            idempotency_key=f"rpt:{report.id}",
        )
        report.file_key, report.render_job_id = rendered.file_id, rendered.file_id
    return await platform.fetch_file(report.file_key)
