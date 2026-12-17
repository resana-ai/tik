"""Internal API for the checks worker (spec §6 "internal (mTLS)").

In a cluster the worker reaches this through a NetworkPolicy and mTLS; locally and in tests a shared
secret in ``X-Internal-Token`` stands in. The worker receives the decrypted inputs of one check only
while that check's job is locked to it, and sends back results, never raw provider answers.
"""

import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from tik_api.deps import PlatformDep, SystemDB
from tik_api.errors import Problem
from tik_api.models.core import Check, CheckJob
from tik_api.schemas.checks import ClaimJobIn, ReferenceSummaryIn, ResultIn
from tik_api.services import providers, references, results
from tik_api.services.common import get_or_404
from tik_api.settings import get_settings


async def internal_only(x_internal_token: Annotated[str | None, Header()] = None) -> None:
    expected = get_settings().internal_token.get_secret_value()
    if not expected or not x_internal_token or not hmac.compare_digest(x_internal_token, expected):
        raise Problem(401, "unauthenticated", "Authentication required")


router = APIRouter(
    prefix="/internal/v1", tags=["internal"], dependencies=[Depends(internal_only)], include_in_schema=False
)


class HealthIn(BaseModel):
    ok: bool
    latency_ms: int = Field(ge=0)
    cost: int = Field(default=0, ge=0)


@router.post("/check-jobs/claim", summary="Take the next due job")
async def claim(body: ClaimJobIn, session: SystemDB, platform: PlatformDep) -> Any:
    settings = get_settings()
    if settings.env in {"staging", "prod"} or not settings.allow_sandbox_providers:
        if not settings.verification_enabled or not body.adapters:
            return Response(status_code=204)
        await providers.announce(session, body.adapters)
        active = await providers.available_checks(session, settings)
        local = set(body.adapters.values())
        body.kinds = [
            kind
            for kind in body.kinds
            if kind in active and kind in providers.REQUIRED and providers.REQUIRED[kind] <= local
        ]
        if not body.kinds:
            return Response(status_code=204)
    job = await results.claim_next_job(session, platform, body.worker_id, body.kinds)
    return job if job is not None else Response(status_code=204)


@router.get("/checks/{check_id}/inputs", summary="The decrypted inputs of a check, while its job runs")
async def inputs(check_id: str, session: SystemDB, platform: PlatformDep) -> dict[str, Any]:
    from tik_api.models.core import VerificationRequest

    check = await get_or_404(session, Check, check_id)
    locked = await session.scalar(
        select(CheckJob).where(CheckJob.check_id == check_id, CheckJob.status == "locked").limit(1)
    )
    if locked is None:
        raise Problem(409, "invalid-transition", "The check has no running job")
    request = await session.get(VerificationRequest, check.request_id)
    assert request is not None
    return await results.job_inputs(session, platform, check, request)


@router.post("/checks/{check_id}/result", summary="Record the outcome of a job")
async def result(check_id: str, body: ResultIn, session: SystemDB, platform: PlatformDep) -> dict[str, str]:
    check = await results.record_result(session, platform, get_settings(), check_id, body)
    return {"check_id": check.id, "status": check.status}


@router.get("/providers", summary="Providers in priority order, with their circuit state")
async def provider_config(session: SystemDB) -> dict[str, list[dict[str, Any]]]:
    return {"items": await providers.worker_config(session, get_settings())}


@router.post("/providers/{provider_id}/health", summary="Report one call to a provider")
async def provider_health(provider_id: str, body: HealthIn, session: SystemDB) -> dict[str, Any]:
    return providers.view(
        await providers.report_health(session, provider_id, ok=body.ok, latency_ms=body.latency_ms, cost=body.cost)
    )


@router.get("/references/pending", summary="Referee answers waiting for redaction, fraud signals and a summary")
async def pending_references(session: SystemDB) -> dict[str, list[dict[str, Any]]]:
    return {"items": await references.pending_work(session)}


@router.get("/references/summaries-due", summary="Reference checks that need a summary")
async def summaries_due(session: SystemDB) -> dict[str, list[dict[str, Any]]]:
    return {"items": await references.summaries_due(session)}


@router.post("/references/{reference_id}/summary", summary="Redaction and fraud flags of one reference")
async def reference_result(reference_id: str, body: ReferenceSummaryIn, session: SystemDB) -> dict[str, Any]:
    referee = await references.apply_reference_result(session, reference_id, body)
    return {"reference_id": referee.id, "status": referee.status, "fraud_flags": referee.fraud_flags}


@router.get("/checks/{check_id}/references", summary="The redacted answers of a reference check, for the summary")
async def reference_answers(check_id: str, session: SystemDB) -> dict[str, Any]:
    check = await get_or_404(session, Check, check_id)
    return {"check_id": check.id, "status": check.status, "referees": await references.employer_view(session, check)}


@router.post(
    "/checks/{check_id}/reference-summary",
    summary="The summary of a reference check; every point cites a referee and a question",
)
async def check_summary(
    check_id: str, body: ReferenceSummaryIn, session: SystemDB, platform: PlatformDep
) -> dict[str, Any]:
    summary = await references.apply_check_summary(session, platform, check_id, body)
    return {"summary_id": summary.id, "status": summary.status, "points": len(summary.points)}
