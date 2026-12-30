"""Organisation settings, usage, exports and customer webhooks (ATS)."""

import csv
import io
from datetime import UTC, datetime, time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from tik_api.concurrency import check_if_match, set_etag
from tik_api.deps import OrgDB, PlatformDep
from tik_api.errors import Problem, problem_responses
from tik_api.events.catalog import EVENTS, PERSONAL_EVENTS
from tik_api.models.core import PLATFORM, Check, Package, VerificationRequest
from tik_api.security import ADMIN, Principal, require
from tik_api.services import providers, requests
from tik_api.services.common import audit
from tik_api.settings import get_settings
from tik_common.jalali import month_bounds

router = APIRouter(tags=["organisation"])
Admin = Annotated[Principal, Depends(require("tik.org:write", *ADMIN))]
AdminRead = Annotated[Principal, Depends(require("tik.org:write", *ADMIN))]
EMPLOYER_EVENTS = sorted(e for e in EVENTS if e not in PERSONAL_EVENTS)


class SettingsOut(BaseModel):
    org_id: str
    default_package_id: str | None
    reference_retention_months: int
    require_manager_reference: bool
    candidate_notice_days: int
    report_access: str
    invite_channels: list[str]
    invite_expiry_days: int
    billing_mode: str
    test_mode: bool
    version: int


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_package_id: str | None = None
    reference_retention_months: int | None = Field(default=None, ge=1, le=12)  # at most 12
    require_manager_reference: bool | None = None
    candidate_notice_days: int | None = Field(default=None, ge=5, le=30)  # fewer than 5 is not allowed
    report_access: Literal["requester_and_admins", "team"] | None = None
    invite_channels: list[Literal["sms", "email", "telegram", "bale"]] | None = Field(default=None, min_length=1)
    invite_expiry_days: int | None = Field(default=None, ge=1, le=7)
    billing_mode: Literal["prepaid", "invoice"] | None = None
    test_mode: bool | None = None


class WebhookIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: Annotated[str, Field(pattern=r"^https://\S+$", max_length=500)]
    events: list[str] = Field(min_length=1, max_length=len(EVENTS))


def _out(row: Any) -> SettingsOut:
    return SettingsOut(
        org_id=row.org_id,
        default_package_id=row.default_package_id,
        reference_retention_months=row.reference_retention_months,
        require_manager_reference=row.require_manager_reference,
        candidate_notice_days=row.candidate_notice_days,
        report_access=row.report_access,
        invite_channels=row.invite_channels,
        invite_expiry_days=row.invite_expiry_days,
        billing_mode=row.billing_mode,
        test_mode=row.test_mode,
        version=row.version,
    )


@router.get("/org/settings", summary="The organisation's settings")
async def get_org_settings(principal: AdminRead, session: OrgDB, response: Response) -> SettingsOut:
    row = await requests.org_settings(session, principal.org_id or "")
    set_etag(response, row.version)
    return _out(row)


@router.patch("/org/settings", summary="Change settings (If-Match)", responses=problem_responses(412, 428))
async def patch_org_settings(
    body: SettingsPatch,
    principal: Admin,
    session: OrgDB,
    response: Response,
    if_match: Annotated[str | None, Header()] = None,
) -> SettingsOut:
    org = principal.org_id or ""
    # Keep the same lock order as archive_package. Standard, read-only packages
    # belong to the platform and must not require an employer update lock.
    package = None
    if body.default_package_id is not None:
        package = await session.scalar(
            select(Package).where(Package.id == body.default_package_id, Package.tenant_id == org).with_for_update()
        )
        if package is None:
            package = await session.scalar(
                select(Package).where(Package.id == body.default_package_id, Package.tenant_id == PLATFORM)
            )
        if package is None or package.status != "active":
            raise Problem(404, "unknown-package", "Unknown package")
    row = await requests.org_settings(session, org)
    await session.refresh(row, with_for_update=True)
    check_if_match(if_match, row.version)
    if package is not None and package.id != row.default_package_id:
        await providers.require_checks(session, get_settings(), [str(c["type"]) for c in package.checks])
    if "default_package_id" in body.model_fields_set:
        row.default_package_id = body.default_package_id
    for key, value in body.model_dump(exclude_none=True, exclude={"default_package_id"}).items():
        setattr(row, key, value)
    row.version += 1
    set_etag(response, row.version)
    audit(
        session,
        tenant_id=row.org_id,
        actor=principal.sub,
        action="org.settings",
        target=row.org_id,
        details={"fields": sorted(body.model_dump(exclude_none=True))},
    )
    return _out(row)


@router.get("/org/usage", summary="Checks by type for a Jalali month (YYYY-MM)")
async def org_usage(
    principal: AdminRead,
    session: OrgDB,
    month: Annotated[str | None, Query(pattern=r"^1[34]\d\d-(0[1-9]|1[0-2])$")] = None,
) -> dict[str, Any]:
    from tik_api import clock
    from tik_common.jalali import to_jalali

    today = to_jalali(clock.now().date())
    year, mon = (int(month[:4]), int(month[5:])) if month else (today.year, today.month)
    first, last = month_bounds(year, mon)
    start, end = datetime.combine(first, time.min, tzinfo=UTC), datetime.combine(last, time.max, tzinfo=UTC)
    rows = (
        await session.execute(
            select(Check.type, func.count())
            .where(Check.tenant_id == principal.org_id, Check.billed_at >= start, Check.billed_at <= end)
            .group_by(Check.type)
        )
    ).all()
    return {
        "month": f"{year:04d}-{mon:02d}",
        "from": first.isoformat(),
        "to": last.isoformat(),
        "by_type": {t: n for t, n in rows},
        "total": sum(n for _, n in rows),
    }


@router.get(
    "/org/requests/export",
    summary="CSV of requests with external_ref and status (no results)",
    responses={200: {"content": {"text/csv": {}}}},
)
async def export_requests(
    principal: AdminRead,
    session: OrgDB,
    from_: Annotated[str | None, Query(alias="from", pattern=r"^\d{4}-\d{2}-\d{2}$")] = None,
    to: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}-\d{2}$")] = None,
) -> Response:
    stmt = (
        select(VerificationRequest)
        .where(VerificationRequest.tenant_id == principal.org_id)
        .order_by(VerificationRequest.created_at)
    )
    if from_:
        stmt = stmt.where(VerificationRequest.created_at >= datetime.fromisoformat(from_).replace(tzinfo=UTC))
    if to:
        stmt = stmt.where(
            VerificationRequest.created_at <= datetime.fromisoformat(to).replace(tzinfo=UTC, hour=23, minute=59)
        )
    rows = (await session.scalars(stmt.limit(5000))).all()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        ["request_id", "external_ref", "status", "package_id", "purpose", "created_at", "due_at", "delivered_at"]
    )
    for r in rows:
        writer.writerow(
            [
                r.id,
                r.external_ref or "",
                r.status,
                r.package_id or "",
                r.purpose,
                r.created_at.isoformat(),
                r.due_at.isoformat() if r.due_at else "",
                r.delivered_at.isoformat() if r.delivered_at else "",
            ]
        )
    audit(
        session,
        tenant_id=principal.org_id,
        actor=principal.sub,
        action="org.export",
        target="requests",
        details={"rows": len(rows)},
    )
    return Response(
        out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="tik-requests.csv"'},
    )


@router.get(
    "/webhook-event-types",
    summary="Events an organisation can receive (ids only; personal wallet events never go to organisations)",
)
async def webhook_event_types() -> dict[str, list[dict[str, str]]]:
    return {"items": [{"type": name, "description": (EVENTS[name].__doc__ or "").strip()} for name in EMPLOYER_EVENTS]}


@router.get("/org/webhooks", summary="Webhook subscriptions of the organisation (created in Core)")
async def list_webhooks(principal: AdminRead, platform: PlatformDep) -> dict[str, list[dict[str, Any]]]:
    return {"items": await platform.webhooks(principal.org_id or "")}


@router.post("/org/webhooks", status_code=201, summary="Subscribe a URL to Tik events (HMAC-signed, ids only)")
async def create_webhook(body: WebhookIn, principal: Admin, platform: PlatformDep) -> dict[str, Any]:
    unknown = sorted(set(body.events) - set(EMPLOYER_EVENTS))
    if unknown:
        raise Problem(422, "validation-error", "Unknown or personal events", events=unknown)
    return await platform.create_webhook(org_id=principal.org_id or "", url=body.url, events=body.events)


@router.delete("/org/webhooks/{webhook_id}", status_code=204, summary="Remove a subscription")
async def delete_webhook(webhook_id: str, principal: Admin, platform: PlatformDep) -> Response:
    await platform.delete_webhook(org_id=principal.org_id or "", webhook_id=webhook_id)
    return Response(status_code=204)


@router.post("/org/webhooks/{webhook_id}/test", summary="Send a test delivery")
async def test_webhook(webhook_id: str, principal: Admin, platform: PlatformDep) -> dict[str, Any]:
    return await platform.test_webhook(org_id=principal.org_id or "", webhook_id=webhook_id)
