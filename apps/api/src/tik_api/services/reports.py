"""Reports: built from the results of the checks, versioned, with a candidate copy (spec §3 "report").

A report has facts, a source and an assurance level for every check, and nothing else: no overall
score, no recommendation, no national code, birth date or photo. Referee answers and summaries are
in the employer's version only.
"""

import json
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain import rules
from tik_api.domain.statuses import CHECK_FINAL, CheckStatus
from tik_api.ids import new_id
from tik_api.models.core import Check, CheckConsent, Claim, Subject, VerificationRequest
from tik_api.models.outcomes import Dispute, Report
from tik_api.models.people import Referee, ReferenceSummary
from tik_api.models.wallet import OrgSettings
from tik_api.services.common import audit, emit, seal, unseal

# the only claim fields that appear in a report, per type; never a national code or a date of birth
REPORT_FIELDS: dict[str, tuple[str, ...]] = {
    "degree": ("institution", "degree", "field", "graduation_year"),
    "employment": ("employer", "title", "period"),
    "certificate": ("name", "issuer", "issued_on", "expires_on"),
}
LABELS_FA = {
    "title": "عنوان", "period": "بازه‌ی اشتغال", "employer": "شرکت", "institution": "دانشگاه", "degree": "مقطع",
    "field": "رشته", "graduation_year": "سال فارغ‌التحصیلی", "name": "نام", "issuer": "صادرکننده",
}  # fmt: skip
LABELS_EN = {
    "title": "Title", "period": "Period", "employer": "Employer", "institution": "University", "degree": "Degree",
    "field": "Field", "graduation_year": "Graduation year", "name": "Name", "issuer": "Issuer",
}  # fmt: skip
ORDER = {"identity": 0, "degree": 1, "employment": 2, "certificate": 3, "reference": 4}


async def claim_values(session: AsyncSession, check: Check) -> tuple[dict[str, str], dict[str, str]]:
    claimed: dict[str, str] = {}
    verified: dict[str, str] = {}
    for claim in (await session.scalars(select(Claim).where(Claim.check_id == check.id))).all():
        if claim.field not in REPORT_FIELDS.get(check.type, ()):
            continue
        if claim.claimed_value_enc:
            claimed[claim.field] = unseal(check.tenant_id, claim.claimed_value_enc)
        if claim.verified_value_enc:
            verified[claim.field] = unseal(check.tenant_id, claim.verified_value_enc)
    return claimed, verified


def _consent_active(check: Check, consents: dict[str, CheckConsent]) -> bool:
    consent = consents.get(check.consent_id or "")
    return consent is not None and consent.revoked_at is None


async def reference_progress(session: AsyncSession, check: Check) -> tuple[int, int]:
    referees = (await session.scalars(select(Referee).where(Referee.check_id == check.id))).all()
    live = [r for r in referees if r.status not in {"excluded", "bounced"} or r.status == "excluded"]
    done = [r for r in referees if r.status in {"submitted", "flagged"}]
    return len(done), len(live)


async def build_sections(
    session: AsyncSession, request: VerificationRequest, *, for_candidate: bool
) -> list[dict[str, Any]]:
    checks = list(
        (await session.scalars(select(Check).where(Check.request_id == request.id).order_by(Check.created_at))).all()
    )
    consents = {
        c.id: c
        for c in (await session.scalars(select(CheckConsent).where(CheckConsent.request_id == request.id))).all()
    }
    summaries = {
        s.check_id: s
        for s in (
            await session.scalars(
                select(ReferenceSummary)
                .where(ReferenceSummary.request_id == request.id)
                .order_by(ReferenceSummary.version)
            )
        ).all()
    }
    sections: list[dict[str, Any]] = []
    for check in sorted(checks, key=lambda c: (ORDER.get(c.type, 9), c.created_at)):
        if check.consent_id and not _consent_active(check, consents):
            continue  # consent withdrawn: the section leaves the report with the consent
        section: dict[str, Any] = {
            "check_id": check.id,
            "type": check.type,
            "status": check.status,
            "result": check.result,
            "assurance_level": check.assurance_level,
            "method": check.method,
            "source": check.source,
            "environment": check.environment,
            "completed_at": check.completed_at,
        }
        if check.status == CheckStatus.DISPUTED:
            section["note"] = {"fa": "در حال بررسی اعتراض", "en": "Under dispute review"}
        if check.type in REPORT_FIELDS and check.status in {"completed", "disputed", "fulfilled_by_credential"}:
            claimed, verified = await claim_values(session, check)
            if claimed:
                section["claimed"] = claimed
            if verified:
                section["verified"] = verified
        if check.explanation:
            section["explanation"] = check.explanation
        elif check.reason_code:
            section["explanation"] = rules.neutral_reason(check.reason_code)
        if check.type == "reference":
            done, total = await reference_progress(session, check)
            section["completed_count"], section["total_count"] = done, total
            summary = summaries.get(check.id)
            if not for_candidate:
                from tik_api.services import references

                section["referees"] = await references.employer_view(session, check)
            if summary is not None and not for_candidate:
                section["summary_id"] = summary.id
                section["summary_status"] = summary.status
        sections.append(section)
    return sections


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, default=lambda o: o.isoformat() if hasattr(o, "isoformat") else str(o)))


async def reference_summary_view(session: AsyncSession, request_id: str) -> dict[str, Any] | None:
    """The latest summary of each reference check, with citations; for the employer only."""
    rows = (
        await session.scalars(
            select(ReferenceSummary)
            .where(ReferenceSummary.request_id == request_id)
            .order_by(ReferenceSummary.version.desc())
        )
    ).all()
    if not rows:
        has_references = await session.scalar(
            select(Check.id)
            .where(
                Check.request_id == request_id, Check.type == "reference", Check.status.in_(("completed", "disputed"))
            )
            .limit(1)
        )
        if has_references is None:
            return None  # no reference check, nothing to summarise
        return {
            "id": None,
            "version": 0,
            "status": "not_ready",
            "points": [],
            "generated_by": "rules",
            "note": {"fa": "خلاصه هنوز آماده نیست", "en": "The summary is not ready yet"},
        }
    latest = rows[0]
    return {
        "id": latest.id,
        "check_id": latest.check_id,
        "version": latest.version,
        "status": latest.status,
        "generated_by": latest.generated_by,
        "points": latest.points,
        "completed_count": latest.completed_count,
        "total_count": latest.total_count,
        "note": None
        if latest.status == "ready"
        else {"fa": "خلاصه هنوز آماده نیست", "en": "The summary is not ready yet"},
    }


async def subject_names(session: AsyncSession, request: VerificationRequest) -> dict[str, Any]:
    """The person's names: as the identity check verified them, else as the employer typed them."""
    if request.subject_id:
        subject = await session.get(Subject, request.subject_id)
        identity = await session.scalar(
            select(Check).where(Check.request_id == request.id, Check.type == "identity", Check.result == "verified")
        )
        if subject is not None and subject.display_name_fa and identity is not None:
            return {
                "display_name_fa": subject.display_name_fa,
                "display_name_en": subject.display_name_en,
                "source": "verified_identity",
            }
    return {"display_name_fa": request.candidate_name, "display_name_en": None, "source": "employer_input"}


async def is_final(session: AsyncSession, request: VerificationRequest) -> bool:
    checks = (await session.scalars(select(Check.status).where(Check.request_id == request.id))).all()
    return bool(checks) and all(CheckStatus(s) in CHECK_FINAL for s in checks)


async def create_version(
    session: AsyncSession, request: VerificationRequest, reason: str, *, notes: list[dict[str, Any]] | None = None
) -> Report:
    """Build the next report version from the current state of the checks."""
    latest = await session.scalar(select(func.max(Report.version)).where(Report.request_id == request.id))
    previous = None
    if latest:
        previous = await session.scalar(select(Report).where(Report.request_id == request.id, Report.version == latest))
    now = clock.now()
    settings_row = await session.get(OrgSettings, request.tenant_id)
    months = settings_row.reference_retention_months if settings_row else 12
    disputes_open = await session.scalar(
        select(func.count())
        .select_from(Dispute)
        .where(Dispute.request_id == request.id, Dispute.status.in_(("open", "under_review")))
    )
    report = Report(
        id=new_id("rpt"),
        tenant_id=request.tenant_id,
        request_id=request.id,
        version=(latest or 0) + 1,
        reason=reason,
        final=await is_final(session, request),
        sections=_jsonable(await build_sections(session, request, for_candidate=False)),
        candidate_sections=_jsonable(await build_sections(session, request, for_candidate=True)),
        summary=_jsonable(await reference_summary_view(session, request.id)),
        subject=await subject_names(session, request),
        candidate_notes=list((previous.candidate_notes if previous else []) + (notes or [])),
        disputes_open=int(disputes_open or 0),
        candidate_copy_at=now,
        retention_until=request.retention_until or now + timedelta(days=30 * months),
    )
    session.add(report)
    await session.flush()
    emit(
        session,
        "tik.report.ready",
        request.id,
        {
            "report_id": report.id,
            "request_id": request.id,
            "tenant_id": request.tenant_id,
            "external_ref": request.external_ref,
            "version": report.version,
            "reason": reason,
        },
        request.tenant_id,
    )
    audit(
        session,
        tenant_id=request.tenant_id,
        actor="system",
        action="report.version",
        target=report.id,
        details={"version": report.version, "reason": reason},
    )
    return report


async def latest_report(session: AsyncSession, request_id: str) -> Report | None:
    return await session.scalar(
        select(Report).where(Report.request_id == request_id).order_by(Report.version.desc()).limit(1)
    )


def seal_note(tenant_id: str, text: str) -> str:
    return seal(tenant_id, text)
