"""Tik staff: the manual queues, disputes, providers and the releases that need two people.

Only tokens with the staff-only scope ``tik.ops:write`` reach these routes; in production they are
served on the internal network only. Every decision carries a reason and is audited.
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from tik_api import clock
from tik_api.deps import PlatformDep, SystemDB
from tik_api.errors import Problem, problem_responses
from tik_api.models.core import Check
from tik_api.models.outcomes import Dispute
from tik_api.models.people import OpsTask
from tik_api.pagination import Cursor, Limit, paginate
from tik_api.security import Principal, require_staff
from tik_api.services import checks as check_service
from tik_api.services import ops, providers
from tik_api.services.common import get_or_404, unseal
from tik_api.settings import get_settings

router = APIRouter(prefix="/ops", tags=["ops"])
Staff = Annotated[Principal, Depends(require_staff())]


class DecisionIn(BaseModel):
    decision: dict[str, Any] = Field(
        description="outcome, verified values, source, reason_code: depends on the kind of task"
    )
    reason: str = Field(min_length=5, max_length=500, description="Why: kept in the audit log")


class DisputeDecisionIn(BaseModel):
    outcome: Literal["upheld", "rejected"]
    correction: dict[str, str] | None = None
    note: str | None = Field(default=None, max_length=1000)
    reason: str = Field(min_length=5, max_length=500)


class ProviderPatch(BaseModel):
    priority: int | None = Field(default=None, ge=1, le=10_000)
    status: Literal["healthy", "degraded", "down", "disabled"] | None = None


class ConsentTextIn(BaseModel):
    check_type: Literal["identity", "degree", "employment", "certificate", "reference", "referee", "hr"]
    lang: Literal["fa", "en"]
    body: str = Field(min_length=200, max_length=6000)


class QuestionnaireIn(BaseModel):
    role_family: Literal["general", "technical", "client"]
    lang: Literal["fa", "en"]
    questions: list[dict[str, Any]] = Field(min_length=8, max_length=12)


class RevokeBatchIn(BaseModel):
    kid: str = Field(min_length=3, max_length=60)
    reason: str = Field(min_length=5, max_length=500)


@router.get("/tasks", summary="The manual queue")
async def list_tasks(
    principal: Staff,
    session: SystemDB,
    kind: str | None = None,
    status_: Annotated[str | None, Query(alias="status")] = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> dict[str, Any]:
    stmt = select(OpsTask)
    if kind:
        stmt = stmt.where(OpsTask.kind == kind)
    stmt = (
        stmt.where(OpsTask.status == status_)
        if status_
        else stmt.where(OpsTask.status.in_(("open", "in_progress", "awaiting_second_approval")))
    )
    rows, next_cursor = await paginate(
        session, stmt, created_at=OpsTask.created_at, id_=OpsTask.id, limit=limit, cursor=cursor
    )
    return {"items": [await ops.task_view(session, t) for t in rows], "next_cursor": next_cursor}


@router.get("/tasks/{task_id}", summary="One task with only the fields its kind needs")
async def get_task(task_id: str, principal: Staff, session: SystemDB) -> dict[str, Any]:
    return await ops.task_view(session, await get_or_404(session, OpsTask, task_id))


@router.post("/tasks/{task_id}/claim", summary="Take a task")
async def claim_task(task_id: str, principal: Staff, session: SystemDB) -> dict[str, Any]:
    task = await get_or_404(session, OpsTask, task_id)
    return await ops.task_view(session, await ops.claim(session, task, principal))


@router.post(
    "/tasks/{task_id}/decisions",
    summary="Record a decision (negative results and identity fallbacks need a second person)",
    responses=problem_responses(403, 409),
)
async def decide_task(
    task_id: str, body: DecisionIn, principal: Staff, session: SystemDB, platform: PlatformDep
) -> dict[str, Any]:
    task = await session.get(OpsTask, task_id, with_for_update=True)
    if task is None:
        raise Problem(404, "not-found", "Not found")
    task = await ops.decide(
        session, platform, get_settings(), principal, task, decision=body.decision, reason=body.reason
    )
    return await ops.task_view(session, task)


@router.get("/disputes", summary="Disputes and their SLA")
async def list_disputes(
    principal: Staff, session: SystemDB, status_: Annotated[str | None, Query(alias="status")] = None
) -> dict[str, Any]:
    stmt = select(Dispute).order_by(Dispute.sla_due_at)
    stmt = (
        stmt.where(Dispute.status == status_) if status_ else stmt.where(Dispute.status.in_(("open", "under_review")))
    )
    out = []
    disputes = (await session.scalars(stmt.limit(200))).all()
    checks = {c.id: c for c in await session.scalars(select(Check).where(Check.id.in_({d.check_id for d in disputes})))}
    tasks = {
        t.dispute_id: t
        for t in await session.scalars(select(OpsTask).where(OpsTask.dispute_id.in_([d.id for d in disputes])))
    }
    for dispute in disputes:
        check = checks.get(dispute.check_id)
        task = tasks.get(dispute.id)
        out.append(
            {
                "id": dispute.id,
                "check_id": dispute.check_id,
                "check_type": check.type if check else None,
                "status": dispute.status,
                "sla_due_at": dispute.sla_due_at,
                "overdue": dispute.sla_due_at < clock.now(),
                "reason": unseal(dispute.tenant_id, dispute.reason_enc),
                "evidence": len(dispute.evidence_file_ids),
                "task_id": task.id if task else None,
                "proposal": task.proposal if task else None,
            }
        )
    return {"items": out}


@router.post(
    "/disputes/{dispute_id}/decisions", summary="Decide a dispute (two people)", responses=problem_responses(403, 409)
)
async def decide_dispute(
    dispute_id: str, body: DisputeDecisionIn, principal: Staff, session: SystemDB, platform: PlatformDep
) -> dict[str, Any]:
    task = await session.scalar(select(OpsTask).where(OpsTask.dispute_id == dispute_id).with_for_update())
    if task is None:
        raise Problem(404, "not-found", "Not found")
    decision: dict[str, Any] = {"outcome": body.outcome}
    if body.correction:
        decision["correction"] = body.correction
    if body.note:
        decision["note"] = body.note
    task = await ops.decide(session, platform, get_settings(), principal, task, decision=decision, reason=body.reason)
    return await ops.task_view(session, task)


@router.get("/providers", summary="Providers: health, latency, cost")
async def list_providers(principal: Staff, session: SystemDB) -> dict[str, Any]:
    from datetime import timedelta

    rows = await providers.list_all(session)
    return {
        "items": [providers.view(p) for p in rows],
        "costs_24h": await providers.cost_report(session, clock.now() - timedelta(days=1)),
        "sandbox_allowed": get_settings().allow_sandbox_providers,
    }


@router.get("/providers/{provider_id}", summary="One provider")
async def get_provider(provider_id: str, principal: Staff, session: SystemDB) -> dict[str, Any]:
    from tik_api.models.core import Provider

    return providers.view(await get_or_404(session, Provider, provider_id))


@router.patch("/providers/{provider_id}", summary="Change a provider's priority or switch it off or on")
async def patch_provider(provider_id: str, body: ProviderPatch, principal: Staff, session: SystemDB) -> dict[str, Any]:
    return providers.view(
        await providers.patch(
            session, get_settings(), provider_id, priority=body.priority, status=body.status, actor=principal.sub
        )
    )


def _release(kind: str, context: dict[str, Any], principal: Principal) -> OpsTask:
    task = check_service.new_ops_task("document_review", tenant_id="platform", context=context)
    task.kind, task.needs_two_person, task.assignee = kind, True, None
    task.proposal = {"by": principal.sub, "reason": "proposed", "outcome": "release"}
    task.status = "awaiting_second_approval"
    task.assignee = principal.sub
    return task


@router.post(
    "/consent-texts",
    status_code=202,
    summary="Propose a new consent text version (legal review; a second person releases it)",
)
async def propose_consent_text(body: ConsentTextIn, principal: Staff, session: SystemDB) -> dict[str, Any]:
    task = _release("consent_text_release", body.model_dump(), principal)
    session.add(task)
    await session.flush()
    return {"task_id": task.id, "status": task.status}


@router.post(
    "/questionnaires", status_code=202, summary="Propose a new questionnaire version (a second person releases it)"
)
async def propose_questionnaire(body: QuestionnaireIn, principal: Staff, session: SystemDB) -> dict[str, Any]:
    task = _release("questionnaire_release", body.model_dump(), principal)
    session.add(task)
    await session.flush()
    return {"task_id": task.id, "status": task.status}


@router.post(
    "/credentials/revoke-batch",
    status_code=202,
    summary="Key incident: revoke every credential signed with a key and issue it again (two people)",
)
async def revoke_batch(body: RevokeBatchIn, principal: Staff, session: SystemDB) -> dict[str, Any]:
    task = _release("key_revocation", {"kid": body.kid, "reason": body.reason}, principal)
    session.add(task)
    await session.flush()
    return {"task_id": task.id, "status": task.status}
