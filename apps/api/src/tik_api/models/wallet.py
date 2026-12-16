"""The wallet: credentials, shares and the issuer's published state."""

from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tik_api.db import Base, TenantMixin, TimestampMixin, VersionMixin, utcnow
from tik_api.models.core import jsonb_dict, jsonb_list


class StatusList(Base, TimestampMixin):
    """A Bitstring Status List: one bit per credential, published signed (spec §4)."""

    __tablename__ = "status_lists"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # sl_…
    purpose: Mapped[str] = mapped_column(String(12))  # revocation | suspension
    size: Mapped[int] = mapped_column(Integer)
    bits: Mapped[bytes] = mapped_column(LargeBinary)
    version: Mapped[int] = mapped_column(Integer, default=1)
    allocated: Mapped[int] = mapped_column(Integer, default=0)
    published_at: Mapped[datetime | None] = mapped_column(default=None)
    dirty: Mapped[bool] = mapped_column(default=False)  # changed since last publication


class IssuerKey(Base):
    """Public metadata of an issuer key; the private key lives only in configuration or Vault."""

    __tablename__ = "issuer_keys"

    kid: Mapped[str] = mapped_column(String(60), primary_key=True)
    alg: Mapped[str] = mapped_column(String(12), default="ES256")
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | retired | compromised
    public_jwk: Mapped[dict[str, Any]] = jsonb_dict()
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    rotated_at: Mapped[datetime | None] = mapped_column(default=None)


class Credential(Base, TenantMixin, TimestampMixin):
    __tablename__ = "credentials"
    __table_args__ = (
        UniqueConstraint("status_list_id", "status_list_index", name="uq_credential_status_slot"),
        Index("ix_credentials_user", "user_id", "type"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # vc_…
    subject_id: Mapped[str] = mapped_column(ForeignKey("subjects.id"), index=True)
    user_id: Mapped[str] = mapped_column(String(80))
    type: Mapped[str] = mapped_column(String(24))
    format: Mapped[str] = mapped_column(String(12), default="sd_jwt_vc")
    title: Mapped[str] = mapped_column(String(200))  # «کارشناسی مهندسی کامپیوتر — دانشگاه شیراز»
    claims_digest: Mapped[str] = mapped_column(String(64))
    claims_enc: Mapped[str] = mapped_column(Text)  # the claim values, encrypted; the JWT holds digests only
    issued_jwt: Mapped[str] = mapped_column(Text)
    disclosures_enc: Mapped[str] = mapped_column(Text)  # the disclosures, encrypted
    kid: Mapped[str] = mapped_column(String(60))
    assurance_level: Mapped[str] = mapped_column(String(20))
    environment: Mapped[str] = mapped_column(String(12), default="production")
    status_list_id: Mapped[str] = mapped_column(ForeignKey("status_lists.id"))
    status_list_index: Mapped[int] = mapped_column(Integer)
    suspension_list_id: Mapped[str | None] = mapped_column(String(40), default=None)
    suspension_index: Mapped[int | None] = mapped_column(Integer, default=None)
    source_check_id: Mapped[str | None] = mapped_column(String(40), index=True, default=None)
    issued_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(default=None)
    visibility: Mapped[bool] = mapped_column(default=False)  # the tick on the Core profile
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | suspended | revoked
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
    revoke_reason: Mapped[str | None] = mapped_column(String(40), default=None)
    expiry_reminded_at: Mapped[datetime | None] = mapped_column(default=None)


class Share(Base, TenantMixin, TimestampMixin):
    __tablename__ = "shares"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # shr_… (unguessable: uuid7 random bits)
    user_id: Mapped[str] = mapped_column(String(80), index=True)
    credential_ids: Mapped[list[str]] = jsonb_list()
    disclosed_fields: Mapped[dict[str, list[str]]] = jsonb_dict()
    audience: Mapped[dict[str, Any]] = jsonb_dict()  # {"type": "link"} | {"type": "org", "org_id": …}
    expires_at: Mapped[datetime] = mapped_column()
    view_count: Mapped[int] = mapped_column(Integer, default=0)
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
    revoke_reason: Mapped[str | None] = mapped_column(String(40), default=None)
    state: Mapped[str] = mapped_column(String(24), default="active")  # active | pending_confirmation
    approval_id: Mapped[str | None] = mapped_column(String(60), default=None)
    created_by_agent: Mapped[str | None] = mapped_column(String(80), default=None)
    confirmed_at: Mapped[datetime | None] = mapped_column(default=None)
    purge_at: Mapped[datetime | None] = mapped_column(default=None)


class ShareView(Base, TenantMixin):
    """One opening of a share: kind and time only, never an address (spec §3)."""

    __tablename__ = "share_views"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    share_id: Mapped[str] = mapped_column(ForeignKey("shares.id"), index=True)
    viewer_kind: Mapped[str] = mapped_column(String(8))  # org | link
    org_id: Mapped[str | None] = mapped_column(String(40), default=None)
    viewed_at: Mapped[datetime] = mapped_column(default=utcnow)
    purge_at: Mapped[datetime | None] = mapped_column(default=None)


class OrgSettings(Base, TimestampMixin, VersionMixin):
    __tablename__ = "org_settings"

    org_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    default_package_id: Mapped[str | None] = mapped_column(String(40), default=None)
    reference_retention_months: Mapped[int] = mapped_column(Integer, default=12)
    require_manager_reference: Mapped[bool] = mapped_column(default=False)
    candidate_notice_days: Mapped[int] = mapped_column(Integer, default=5)
    report_access: Mapped[str] = mapped_column(String(24), default="requester_and_admins")
    invite_channels: Mapped[list[str]] = mapped_column(JSONB, default=lambda: ["sms", "email"])
    invite_expiry_days: Mapped[int] = mapped_column(Integer, default=7)
    billing_mode: Mapped[str] = mapped_column(String(12), default="prepaid")
    test_mode: Mapped[bool] = mapped_column(default=False)


class RequestView(Base, TenantMixin, TimestampMixin):
    """A private pin. The encrypted payload can contain candidate search text."""

    __tablename__ = "request_views"
    __table_args__ = (Index("ix_request_views_owner", "user_id", "tenant_id"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(80))
    payload_enc: Mapped[str] = mapped_column(Text)


class UserSettings(Base, TimestampMixin, VersionMixin):
    __tablename__ = "user_settings"

    user_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(40), default="personal", index=True)
    language: Mapped[str] = mapped_column(String(4), default="fa")
    profile_badges: Mapped[dict[str, bool]] = jsonb_dict()
    default_share_expiry_days: Mapped[int] = mapped_column(Integer, default=30)
    notify: Mapped[dict[str, Any]] = jsonb_dict()
    plan: Mapped[str] = mapped_column(String(12), default="pay_per_item")  # pay_per_item | plus


class ReportAccess(Base, TenantMixin):
    """Which member may open which request's report (the relation ``tik_report_reader``), mirrored
    here so access can be cut within the same transaction as a membership change."""

    __tablename__ = "report_readers"

    request_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    granted_at: Mapped[datetime] = mapped_column(default=utcnow)
