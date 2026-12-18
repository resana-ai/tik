"""State changes of requests and checks, in one place so an event is queued exactly when a status moves."""

from datetime import datetime
from typing import Any

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.domain.statuses import (
    CHECK_FINAL,
    CHECK_TRANSITIONS,
    REQUEST_FINAL,
    CheckStatus,
    RequestStatus,
    ensure_transition,
)
from tik_api.models.core import Check, CheckJob, VerificationRequest
from tik_api.models.people import OpsTask
from tik_api.services import reports
from tik_api.services.common import audit, emit

log = structlog.get_logger()

# a check the person agreed to, whatever it is doing now
CONSENTED_FAMILY = frozenset(
    {
        CheckStatus.CONSENTED, CheckStatus.AWAITING_INPUT, CheckStatus.QUEUED, CheckStatus.IN_PROGRESS,
        CheckStatus.AWAITING_PROVIDER, CheckStatus.MANUAL_REVIEW, CheckStatus.COMPLETED, CheckStatus.DISPUTED,
        CheckStatus.FULFILLED_BY_CREDENTIAL,
    }
)  # fmt: skip


def set_check_status(check: Check, target: CheckStatus, **fields: Any) -> None:
    ensure_transition(CHECK_TRANSITIONS, CheckStatus(check.status), target)
    check.status = target.value
    check.version += 1
    for key, value in fields.items():
        setattr(check, key, value)


async def counts(session: AsyncSession, request_id: str) -> tuple[int, int]:
    statuses = (await session.scalars(select(Check.status).where(Check.request_id == request_id))).all()
    return sum(CheckStatus(s) in CONSENTED_FAMILY for s in statuses), len(statuses)


def emit_request_status(session: AsyncSession, request: VerificationRequest, consented: int, total: int) -> None:
    emit(
        session,
        "tik.request.status_changed",
        request.id,
        {
            "request_id": request.id,
            "tenant_id": request.tenant_id,
            "external_ref": request.external_ref,
            "status": request.status,
            "consented_checks": consented,
            "total_checks": total,
        },
        request.tenant_id,
    )


async def set_request_status(
    session: AsyncSession, request: VerificationRequest, target: RequestStatus, reason: str | None = None
) -> bool:
    if request.status == target.value:
        return False
    request.status = target.value
    request.version += 1
    if reason:
        request.closed_reason = reason
    if target is RequestStatus.DELIVERED:
        request.delivered_at = clock.now()
    consented, total = await counts(session, request.id)
    emit_request_status(session, request, consented, total)
    audit(
        session,
        tenant_id=request.tenant_id,
        actor="system",
        action=f"request.{target.value}",
        target=request.id,
        details={"reason": reason},
    )
    return True


async def recompute_request(session: AsyncSession, request: VerificationRequest) -> None:
    """Move the request to the status its checks imply (spec §4 "request state machine")."""
    if RequestStatus(request.status) in REQUEST_FINAL:
        return
    statuses = [
        CheckStatus(s)
        for s in (await session.scalars(select(Check.status).where(Check.request_id == request.id))).all()
    ]
    if not statuses:
        return
    consented = [s for s in statuses if s in CONSENTED_FAMILY]
    if all(s in CHECK_FINAL for s in statuses):
        if not consented:  # nobody agreed to anything: declined, expired or cancelled
            declined = all(s is CheckStatus.DECLINED for s in statuses)
            expired = any(s is CheckStatus.EXPIRED for s in statuses)
            target = RequestStatus.EXPIRED if expired and not declined else RequestStatus.CANCELLED
            await set_request_status(session, request, target, "declined" if declined else None)
            return
        if RequestStatus(request.status) is not RequestStatus.REPORT_READY:
            await set_request_status(session, request, RequestStatus.REPORT_READY)
            await reports.create_version(session, request, "initial")
        return
    if consented and RequestStatus(request.status) is RequestStatus.AWAITING_CONSENT:
        await set_request_status(session, request, RequestStatus.IN_PROGRESS)


async def cancel_check_work(
    session: AsyncSession, check: Check, *, status: CheckStatus = CheckStatus.CANCELLED
) -> None:
    """Stop everything queued for a check: its jobs and its open manual tasks."""
    await session.execute(
        update(CheckJob)
        .where(CheckJob.check_id == check.id, CheckJob.status.in_(("queued", "locked")))
        .values(status="cancelled")
    )
    await session.execute(
        update(OpsTask)
        .where(OpsTask.check_id == check.id, OpsTask.status.in_(("open", "in_progress", "awaiting_second_approval")))
        .values(status="cancelled", closed_at=clock.now())
    )
    if CheckStatus(check.status) not in CHECK_FINAL and CheckStatus(check.status) not in {CheckStatus.DISPUTED}:
        set_check_status(check, status)


def emit_check_completed(session: AsyncSession, check: Check, request: VerificationRequest, at: datetime) -> None:
    emit(
        session,
        "tik.check.completed",
        request.id,
        {
            "check_id": check.id,
            "request_id": request.id,
            "tenant_id": None if request.tenant_id == "personal" else request.tenant_id,
            "type": check.type,
            "external_ref": request.external_ref,
            "completed_at": at.isoformat(),
        },
        None if request.tenant_id == "personal" else request.tenant_id,
    )
