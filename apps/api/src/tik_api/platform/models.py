"""Typed payloads of the Core Platform API (/platform/v1) that this product uses."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class OrgRef(BaseModel):
    id: str
    name: str
    role: str | None = None


class PlatformUser(BaseModel):
    id: str
    name: str
    email: str | None = None
    phone: str | None = None  # the account's verified mobile, null while unverified
    locale: Literal["fa", "en"] = "fa"
    orgs: list[OrgRef] = Field(default_factory=list)


class OrgMember(BaseModel):
    user_id: str
    name: str
    role: str
    department: str | None = None


class OtpChallenge(BaseModel):
    id: str
    expires_at: datetime
    destination_masked: str


class Upload(BaseModel):
    file_id: str
    upload_url: str
    expires_at: datetime


class StoredFile(BaseModel):
    file_id: str
    scan: Literal["clean", "pending", "infected"] = "pending"
    content_type: str = "application/octet-stream"
    size: int = 0


class Recipient(BaseModel):
    """A Resana user, or a contact without an account (candidate, referee, HR); Core keeps no copy
    unless asked to (``retain_recipient``)."""

    user_id: str | None = None
    phone: str | None = None
    email: str | None = None
    locale: Literal["fa", "en"] = "fa"


type Channel = Literal["in_app", "push", "email", "sms", "telegram", "bale"]


def _in_app() -> list[Channel]:
    return ["in_app"]


class Notification(BaseModel):
    recipient: Recipient
    kind: str  # e.g. "tik.report_ready"
    title: dict[str, str]
    body: dict[str, str] | None = None
    link: str | None = None
    org_id: str | None = None
    idempotency_key: str | None = None


class Entitlements(BaseModel):
    plan: str
    limits: dict[str, int] = Field(default_factory=dict)  # -1 = unlimited
    features: list[str] = Field(default_factory=list)

    @field_validator("limits", mode="before")
    @classmethod
    def _unlimited(cls, value: Any) -> Any:
        """Resana Core sends ``null`` for an unlimited allowance; this product uses -1."""
        if isinstance(value, dict):
            return {key: -1 if limit is None else limit for key, limit in value.items()}
        return value

    def limit(self, key: str, default: int = 0) -> int:
        return self.limits.get(key, default)

    def has(self, feature: str) -> bool:
        return feature in self.features


class ParsedDocument(BaseModel):
    """What ``POST /documents/parse`` gives back: the text of each page. Tik reads the fields it
    needs from that text with deterministic extractors and a confidence of its own; a low
    confidence, or no text at all (no OCR available), sends the document to a person."""

    status: Literal["parsed", "failed"] = "failed"
    pages: list[str] = Field(default_factory=list)
    language: str | None = None
    method: str | None = None


class Rendered(BaseModel):
    file_id: str
    url: str | None = None
    sha256: str | None = None


PolicyDecision = Literal["allow", "approval", "deny"]
