from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from tik_api.schemas.common import Out


class AudienceIn(BaseModel):
    type: Literal["link", "org"] = "link"
    org_id: str | None = Field(default=None, max_length=40)


class ShareCreate(BaseModel):
    credential_ids: list[str] = Field(min_length=1, max_length=10)
    disclosed_fields: dict[str, list[str]] = Field(default_factory=dict)  # missing → the minimal default
    audience: AudienceIn = Field(default_factory=AudienceIn)
    expires_in_days: int | None = Field(default=None, ge=1, le=365)


class ShareOut(Out):
    id: str
    url: str
    status: Literal["active", "expired", "revoked", "pending_confirmation"]
    expires_at: datetime
    disclosed_field_count: int
    credential_ids: list[str]
    disclosed_fields: dict[str, list[str]]
    audience: dict[str, Any]
    view_count: int = 0
    approval_id: str | None = None
    created_at: datetime | None = None


class CredentialPatch(BaseModel):
    visibility: bool


class VerifyIn(BaseModel):
    sd_jwt: str | None = Field(default=None, max_length=60_000)  # a presentation: <jwt>~<disclosure>~…~
    vc: dict[str, Any] | None = None  # a W3C VC 2.0 with a Data Integrity proof


class SettingsPatch(BaseModel):
    language: Literal["fa", "en"] | None = None
    profile_badges: dict[str, bool] | None = None
    default_share_expiry_days: Literal[7, 30, 90, 365] | None = None
    notify: dict[str, Any] | None = None
