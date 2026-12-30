"""Packages: what an organisation can ask for, with price, SLA and the consent text of each check."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Response, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import case, or_, select, update

from tik_api.concurrency import check_if_match, set_etag
from tik_api.deps import OrgDB, PersonalDB, PlatformDep, SystemDB
from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.models.core import PLATFORM, Package, VerificationRequest
from tik_api.models.wallet import OrgSettings
from tik_api.schemas.common import CheckType, Money, Out
from tik_api.security import ADMIN, Principal, current_principal, require
from tik_api.services import consents
from tik_api.services.common import audit

router = APIRouter(tags=["packages"])
Admin = Annotated[Principal, Depends(require("tik.org:write", *ADMIN))]


class PackageCheck(BaseModel):
    type: CheckType
    count: int = Field(default=1, ge=1, le=5)
    min_referees: int | None = Field(default=None, ge=2, le=5)
    require_manager: bool | None = None


class PackageIn(BaseModel):
    name_fa: str = Field(min_length=2, max_length=120)
    name_en: str = Field(min_length=2, max_length=120)
    checks: list[PackageCheck] = Field(min_length=1, max_length=8)
    lang: str = Field(default="fa", pattern="^(fa|en)$")

    @model_validator(mode="after")
    def _no_duplicates(self) -> PackageIn:
        if len({(c.type) for c in self.checks}) != len(self.checks):
            raise ValueError("list each check type once and use count for several")
        return self


class PackagePatch(BaseModel):
    name_fa: str | None = Field(default=None, min_length=2, max_length=120)
    name_en: str | None = Field(default=None, min_length=2, max_length=120)
    checks: list[PackageCheck] | None = Field(default=None, min_length=1, max_length=8)


class PackageOut(Out):
    id: str
    name_fa: str
    name_en: str
    checks: list[dict[str, Any]]
    price: Money
    sla_days: int
    lang: str
    status: str
    custom: bool = False
    version: int = 1
    consent: list[dict[str, Any]] | None = None


def _out(row: Package, *, texts: list[dict[str, Any]] | None = None) -> PackageOut:
    return PackageOut(
        id=row.id,
        name_fa=row.name_fa,
        name_en=row.name_en,
        checks=row.checks,
        price=Money(amount=row.price),
        sla_days=row.sla_days,
        lang=row.lang,
        status=row.status,
        custom=row.tenant_id != PLATFORM,
        version=row.version,
        consent=texts,
    )


def _price_of(checks: list[dict[str, Any]]) -> tuple[int, int]:
    from tik_api.domain import checktypes

    price = sum(checktypes.unit_price(c["type"]) * int(c.get("count", 1)) for c in checks)
    sla = max(checktypes.spec_of(c["type"]).sla_days for c in checks)
    return price, sla


@router.get("/packages", summary="Standard packages with price and SLA")
async def list_packages(session: SystemDB, lang: str | None = None) -> dict[str, list[PackageOut]]:
    rows = (
        await session.scalars(
            select(Package)
            .where(Package.tenant_id == PLATFORM, Package.status == "active")
            .order_by(Package.price.desc())
        )
    ).all()
    return {"items": [_out(r) for r in rows]}


@router.get("/packages/{package_id}", summary="One package with the consent text of each of its checks")
async def get_package(
    package_id: str, session: SystemDB, lang: Annotated[str, Query(pattern="^(fa|en)$")] = "fa"
) -> PackageOut:
    row = await session.get(Package, package_id)
    if row is None or (row.tenant_id != PLATFORM):
        raise Problem(404, "not-found", "Not found")
    texts = await consents.current_texts(session, [c["type"] for c in row.checks], lang)
    return _out(
        row, texts=[{"type": k, "version": v.version, "lang": v.lang, "body": v.body} for k, v in texts.items()]
    )


@router.get("/org/packages", summary="The organisation's packages: the standard ones and its own")
async def list_org_packages(
    principal: Annotated[
        Principal, Depends(require("tik.packages:read", *ADMIN, "recruiter", "hiring_manager", "viewer"))
    ],
    session: OrgDB,
) -> dict[str, list[PackageOut]]:
    # New requests use the first supported package unless a person picks another.
    # Put the active preference first without exposing the organisation's settings.
    preferred = (
        select(OrgSettings.default_package_id)
        .where(OrgSettings.org_id == principal.org_id, OrgSettings.tenant_id == principal.org_id)
        .scalar_subquery()
    )
    rows = (
        await session.scalars(
            select(Package)
            .where(
                or_(Package.tenant_id == PLATFORM, Package.tenant_id == principal.org_id), Package.status == "active"
            )
            .order_by(case((Package.id == preferred, 0), else_=1), Package.tenant_id.desc(), Package.price, Package.id)
        )
    ).all()
    return {"items": [_out(r) for r in rows]}


@router.post("/org/packages", status_code=status.HTTP_201_CREATED, summary="Create a custom package")
async def create_package(body: PackageIn, principal: Admin, session: OrgDB, response: Response) -> PackageOut:
    checks = [c.model_dump(exclude_none=True) for c in body.checks]
    price, sla = _price_of(checks)
    row = Package(
        id=new_id("pkg"),
        tenant_id=principal.org_id or "",
        name_fa=body.name_fa,
        name_en=body.name_en,
        checks=checks,
        price=price,
        sla_days=sla,
        lang=body.lang,
    )
    session.add(row)
    await session.flush()
    set_etag(response, row.version)
    audit(session, tenant_id=row.tenant_id, actor=principal.sub, action="package.create", target=row.id)
    return _out(row)


@router.patch("/org/packages/{package_id}", summary="Edit a custom package (If-Match)")
async def patch_package(
    package_id: str,
    body: PackagePatch,
    principal: Admin,
    session: OrgDB,
    response: Response,
    if_match: Annotated[str | None, Header()] = None,
) -> PackageOut:
    row = await session.get(Package, package_id, with_for_update=True)
    if row is None or row.tenant_id != principal.org_id:
        raise Problem(404, "not-found", "Not found")
    check_if_match(if_match, row.version)
    if body.name_fa:
        row.name_fa = body.name_fa
    if body.name_en:
        row.name_en = body.name_en
    if body.checks:
        row.checks = [c.model_dump(exclude_none=True) for c in body.checks]
        row.price, row.sla_days = _price_of(row.checks)
    row.version += 1
    set_etag(response, row.version)
    return _out(row)


@router.delete("/org/packages/{package_id}", status_code=204, summary="Archive a custom package")
async def archive_package(package_id: str, principal: Admin, session: OrgDB) -> Response:
    row = await session.get(Package, package_id, with_for_update=True)
    if row is None or row.tenant_id != principal.org_id:
        raise Problem(404, "not-found", "Not found")
    row.status = "archived"  # requests already made keep working: they hold their own checks
    row.version += 1
    await session.execute(
        update(OrgSettings)
        .where(
            OrgSettings.org_id == principal.org_id,
            OrgSettings.tenant_id == principal.org_id,
            OrgSettings.default_package_id == row.id,
        )
        .values(default_package_id=None, version=OrgSettings.version + 1)
    )
    audit(session, tenant_id=row.tenant_id, actor=principal.sub, action="package.archive", target=row.id)
    return Response(status_code=204)


_ = (VerificationRequest, PlatformDep, PersonalDB, current_principal)
