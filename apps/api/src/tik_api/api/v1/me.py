"""The calling person: who they are, their organisations, what they may do here."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from tik_api.deps import PersonalDB, PlatformDep
from tik_api.schemas.wallet import SettingsPatch
from tik_api.security import ADMIN, READER, RECRUITER, Principal, current_principal, is_staff
from tik_api.services import shares
from tik_api.settings import get_settings

router = APIRouter(tags=["me"])
RELATIONS = ("owner", "admin", "recruiter", "hiring_manager", "viewer", "member")


class OrgRefOut(BaseModel):
    id: str
    name: str
    role: str | None = None


class MeOut(BaseModel):
    id: str
    name: str
    locale: str
    org_id: str | None
    orgs: list[OrgRefOut]
    relations: list[str]
    scopes: list[str]
    is_agent: bool
    can_manage_org: bool
    can_request: bool
    is_staff: bool


class SettingsOut(BaseModel):
    language: str
    profile_badges: dict[str, bool]
    default_share_expiry_days: int
    notify: dict[str, object]
    plan: str


@router.get("/me", summary="The calling person, their organisations and their permissions here")
async def get_me(principal: Annotated[Principal, Depends(current_principal)], platform: PlatformDep) -> MeOut:
    user = await platform.get_user(principal.sub)
    org_id = principal.org_id or (user.orgs[0].id if user.orgs else None)
    relations = [
        relation
        for relation in RELATIONS
        if org_id and await platform.authz_check(subject=principal.subject, relation=relation, object=f"org:{org_id}")
    ]
    return MeOut(
        id=user.id,
        name=user.name,
        locale=user.locale,
        org_id=org_id,
        orgs=[OrgRefOut(id=o.id, name=o.name, role=o.role) for o in user.orgs],
        relations=relations,
        scopes=sorted(principal.scopes),
        is_agent=principal.is_agent,
        can_manage_org=bool(set(relations) & set(ADMIN)),
        can_request=bool(set(relations) & set(RECRUITER)),
        is_staff=is_staff(principal),
    )


@router.get("/me/settings", summary="Personal settings")
async def get_settings_me(
    principal: Annotated[Principal, Depends(current_principal)], session: PersonalDB
) -> SettingsOut:
    row = await shares.user_settings(session, principal.sub)
    return SettingsOut(
        language=row.language,
        profile_badges=row.profile_badges,
        default_share_expiry_days=row.default_share_expiry_days,
        notify=row.notify,
        plan=row.plan,
    )


@router.patch("/me/settings", summary="Change personal settings")
async def patch_settings_me(
    body: SettingsPatch, principal: Annotated[Principal, Depends(current_principal)], session: PersonalDB
) -> SettingsOut:
    row = await shares.user_settings(session, principal.sub)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(row, key, value)
    row.version += 1
    return SettingsOut(
        language=row.language,
        profile_badges=row.profile_badges,
        default_share_expiry_days=row.default_share_expiry_days,
        notify=row.notify,
        plan=row.plan,
    )


_ = (READER, get_settings)
