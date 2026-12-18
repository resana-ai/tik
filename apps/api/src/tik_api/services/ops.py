"""Tik staff work: the manual queues, decisions with a second person where the spec asks for one,
provider health (spec §3 "internal operations"). Every decision is audited with a reason."""

from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain.statuses import CheckStatus, OpsStatus
from tik_api.errors import Problem
from tik_api.models.core import Check, Subject, VerificationRequest
from tik_api.models.people import CompanyDomain, OpsTask, Referee
from tik_api.platform import Platform
from tik_api.security import Principal
from tik_api.services import checks as check_service
from tik_api.services import lifecycle, references
from tik_api.services.common import audit, normalize_contact, seal, unseal
from tik_api.settings import Settings
from tik_common.names import name_key

log = structlog.get_logger()
NEGATIVE = frozenset({"not_verified", "discrepancy"})
HIDDEN = frozenset({"national_id", "mobile", "work_email"})


async def task_view(session: AsyncSession, task: OpsTask) -> dict[str, Any]:
    """What staff see: the task, its non-personal context and only the claim fields the kind needs."""
    out: dict[str, Any] = {
        "id": task.id,
        "kind": task.kind,
        "status": task.status,
        "priority": task.priority,
        "check_id": task.check_id,
        "dispute_id": task.dispute_id,
        "assignee": task.assignee,
        "second_approver": task.second_approver,
        "needs_two_person": task.needs_two_person,
        "sla_due_at": task.sla_due_at,
        "context": task.context,
        "proposal": task.proposal,
        "created_at": task.created_at,
    }
    if task.check_id:
        check = await session.get(Check, task.check_id)
        if check is not None:
            claims = await check_service.read_claims(session, check)
            out["check"] = {
                "type": check.type,
                "status": check.status,
                "method": check.method,
                "environment": check.environment,
            }
            out["claims"] = {k: v for k, v in claims.items() if k not in HIDDEN}
            out["files"] = check.params.get("files", [])
    return out


def ensure_open(task: OpsTask) -> None:
    if task.status in {OpsStatus.DONE.value, OpsStatus.CANCELLED.value}:
        raise Problem(409, "invalid-transition", "The task is already closed")


async def claim(session: AsyncSession, task: OpsTask, staff: Principal) -> OpsTask:
    ensure_open(task)
    if task.assignee and task.assignee != staff.sub and task.status == OpsStatus.IN_PROGRESS.value:
        raise Problem(409, "invalid-transition", "Someone else has this task")
    if task.status == OpsStatus.OPEN.value:
        task.status, task.assignee = OpsStatus.IN_PROGRESS.value, staff.sub
    audit(session, tenant_id=task.tenant_id, actor=staff.sub, action="ops.claim", target=task.id)
    return task


async def decide(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    staff: Principal,
    task: OpsTask,
    *,
    decision: dict[str, Any],
    reason: str,
) -> OpsTask:
    """Apply a decision. A negative result, an identity fallback and a dispute need a second person to
    repeat the same decision; the first call only records the proposal."""
    ensure_open(task)
    outcome = str(decision.get("outcome", ""))
    two_person = task.needs_two_person or outcome in NEGATIVE
    if two_person:
        task.needs_two_person = True
        if task.proposal is None:
            task.proposal, task.status, task.assignee = (
                {**decision, "by": staff.sub, "reason": reason},
                OpsStatus.AWAITING_SECOND_APPROVAL.value,
                staff.sub,
            )
            audit(
                session,
                tenant_id=task.tenant_id,
                actor=staff.sub,
                action="ops.propose",
                target=task.id,
                details={"kind": task.kind, "outcome": outcome},
            )
            return task
        if task.proposal.get("by") == staff.sub:
            raise Problem(403, "two-person-rule", "A second person must approve")
        if {k: v for k, v in task.proposal.items() if k not in {"by", "reason"}} != decision:
            raise Problem(409, "two-person-rule", "The second decision differs from the first")
        task.second_approver = staff.sub
    else:
        task.assignee = task.assignee or staff.sub
    await apply(session, platform, settings, task, decision)
    task.status, task.closed_at = OpsStatus.DONE.value, clock.now()
    audit(
        session,
        tenant_id=task.tenant_id,
        actor=staff.sub,
        action="ops.decide",
        target=task.id,
        details={"kind": task.kind, "outcome": outcome, "reason_given": bool(reason)},
    )
    return task


async def apply(
    session: AsyncSession, platform: Platform, settings: Settings, task: OpsTask, decision: dict[str, Any]
) -> None:
    from tik_api.services.results import complete_check

    if task.kind in {"consent_text_release", "questionnaire_release", "key_revocation"}:
        await apply_release(session, settings, task)
        return
    if task.kind == "dispute_review":
        from tik_api.models.outcomes import Dispute
        from tik_api.services import disputes

        dispute = await session.get(Dispute, task.dispute_id or "", with_for_update=True)
        if dispute is None:
            raise Problem(404, "not-found", "Not found")
        await disputes.decide(
            session,
            platform,
            settings,
            dispute,
            outcome=str(decision.get("outcome")),
            correction=decision.get("correction"),
            note=decision.get("note"),
            actor=task.second_approver or task.assignee or "staff",
        )
        return

    if task.kind == "fraud_review":
        referee = await session.get(Referee, str(task.context.get("referee_id")), with_for_update=True)
        check = await session.get(Check, task.check_id or "", with_for_update=True)
        if referee is None or check is None:
            raise Problem(404, "not-found", "Not found")
        referee.status = "submitted" if decision.get("outcome") == "clear" else "excluded"
        await references.after_progress(session, platform, check)
        return
    check = await session.get(Check, task.check_id or "", with_for_update=True)
    if check is None:
        raise Problem(404, "not-found", "Not found")
    request = await session.get(VerificationRequest, check.request_id)
    assert request is not None
    claims = await check_service.read_claims(session, check)
    environment = "sandbox" if request.test_mode else "production"
    if task.kind == "hr_contact_discovery":
        if decision.get("outcome") == "unable_to_verify":
            await complete_check(
                session,
                platform,
                check,
                request,
                result="unable_to_verify",
                method="employer_confirmation",
                assurance="self_declared",
                source="ops",
                reason_code=str(decision.get("reason_code") or "company_closed"),
                environment=environment,
            )
            return
        contact = normalize_contact(str(decision.get("contact", "")))
        if contact is None or contact[0] != "email":
            raise Problem(422, "invalid-contact", "An HR e-mail address is required")
        await check_service.open_confirmation(
            session, platform, settings, check, request, contact_value=contact[1], source="ops_found"
        )
        lifecycle.set_check_status(check, CheckStatus.IN_PROGRESS)  # waiting for the HR form
        return
    if task.kind == "domain_confirmation":
        if decision.get("outcome") == "verified" and decision.get("domain"):
            domain = str(decision["domain"]).casefold()
            if await session.get(CompanyDomain, domain) is None:
                session.add(
                    CompanyDomain(
                        domain=domain,
                        company_key=name_key(claims.get("employer", "")),
                        company_name=claims.get("employer", ""),
                        confirmed_by=task.assignee or "staff",
                    )
                )
            await complete_check(
                session,
                platform,
                check,
                request,
                result="verified",
                method="work_email",
                assurance="source_verified",
                source="work_email_otp+ops_domain",
                verified={
                    "employer": claims.get("employer", ""),
                    "title": claims.get("title", ""),
                    "period": claims.get("period", ""),
                },
                claimed=claims,
                environment=environment,
            )
        else:
            await complete_check(
                session,
                platform,
                check,
                request,
                result="unable_to_verify",
                method="work_email",
                assurance="self_declared",
                source="ops",
                reason_code="no_response",
                environment=environment,
            )
        return
    # degree_inquiry, document_review, identity_fallback_review
    outcome = str(decision.get("outcome", "unable_to_verify"))
    verified = {str(k): str(v) for k, v in (decision.get("verified") or {}).items()}
    method = (
        "manual"
        if task.kind == "identity_fallback_review"
        else ("document_review" if task.kind == "document_review" else "official_registry")
    )
    assurance = (
        "source_verified"
        if task.kind == "degree_inquiry" and outcome in {"verified", "discrepancy"} and decision.get("source_confirmed")
        else "document_reviewed"
    )
    if task.kind == "identity_fallback_review" and outcome == "verified" and check.subject_id:
        subject = await session.get(Subject, check.subject_id)
        if subject is not None:
            subject.identity_level = "document_reviewed" if not request.test_mode else "sandbox"
            subject.display_name_fa = verified.get("name_fa") or subject.display_name_fa
            subject.display_name_en = verified.get("name_en") or subject.display_name_en
            subject.identity_verified_at, subject.identity_source = clock.now(), "fallback_review"
    await complete_check(
        session,
        platform,
        check,
        request,
        result=outcome,
        method=method,
        assurance=assurance,
        source=str(decision.get("source") or task.kind),
        verified=verified or None,
        claimed=claims,
        reason_code=decision.get("reason_code"),
        environment=environment,
    )


_ = (seal, unseal, select)


async def apply_release(session: AsyncSession, settings: Settings, task: OpsTask) -> None:
    """A reviewed consent text or questionnaire becomes the newest version; a key incident is handled."""
    from tik_api.ids import new_id
    from tik_api.models.core import ConsentText
    from tik_api.models.people import QuestionnaireTemplate
    from tik_api.services import keys
    from tik_common.names import name_key as _  # noqa: F401

    context = task.context
    if task.kind == "consent_text_release":
        latest = await session.scalar(
            select(ConsentText.version)
            .where(ConsentText.check_type == context["check_type"], ConsentText.lang == context["lang"])
            .order_by(ConsentText.version.desc())
            .limit(1)
        )
        from tik_api.domain.consent import text_hash

        session.add(
            ConsentText(
                id=new_id("cnt"),
                check_type=context["check_type"],
                lang=context["lang"],
                version=int(latest or 0) + 1,
                body=context["body"],
                body_hash=text_hash(context["body"]),
                effective_from=clock.now(),
                approved_by=f"{task.assignee},{task.second_approver}",
            )
        )
    elif task.kind == "questionnaire_release":
        latest = await session.scalar(
            select(QuestionnaireTemplate.version)
            .where(
                QuestionnaireTemplate.role_family == context["role_family"],
                QuestionnaireTemplate.lang == context["lang"],
            )
            .order_by(QuestionnaireTemplate.version.desc())
            .limit(1)
        )
        session.add(
            QuestionnaireTemplate(
                id=new_id("qst"),
                role_family=context["role_family"],
                lang=context["lang"],
                version=int(latest or 0) + 1,
                questions=context["questions"],
                status="active",
            )
        )
    else:
        await keys.compromise_key(session, settings, str(context["kid"]), task.second_approver or "staff")
