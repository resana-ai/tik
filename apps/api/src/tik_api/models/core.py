"""The verification workflow: subjects, packages, requests, checks, consents, claims, jobs and
reports (spec §5). Personal data is encrypted at rest (``*_enc``, AES-256-GCM, per-tenant key);
contacts and national codes are compared only as keyed hashes (``*_hmac``)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tik_api.db import Base, TenantMixin, TimestampMixin, VersionMixin, utcnow

PERSONAL = "personal"  # tenant of everything a person owns outside an employer's request
PLATFORM = "platform"  # tenant of standard packages


def jsonb_list() -> Any:
    return mapped_column(JSONB, default=list, server_default="[]")


def jsonb_dict() -> Any:
    return mapped_column(JSONB, default=dict, server_default="{}")


class Subject(Base, TenantMixin, TimestampMixin, VersionMixin):
    """A person who is verified. One per Resana account."""

    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_subjects_user"),
        # one verified identity per national code (spec §5 "keys and constraints")
        Index(
            "uq_subjects_national_id_verified",
            "national_id_hmac",
            unique=True,
            postgresql_where=text("identity_level = 'source_verified'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # sub_…
    user_id: Mapped[str] = mapped_column(String(40))
    display_name_fa: Mapped[str | None] = mapped_column(String(200), default=None)
    display_name_en: Mapped[str | None] = mapped_column(String(200), default=None)
    national_id_hmac: Mapped[str | None] = mapped_column(String(64), default=None)
    mobile_hmac: Mapped[str | None] = mapped_column(String(64), default=None)
    identity_level: Mapped[str] = mapped_column(String(24), default="none")
    identity_verified_at: Mapped[datetime | None] = mapped_column(default=None)
    identity_source: Mapped[str | None] = mapped_column(String(120), default=None)  # provider name


class Package(Base, TimestampMixin, VersionMixin):
    """Standard packages have tenant ``platform``; a custom one belongs to an organisation."""

    __tablename__ = "packages"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # pkg_…
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    name_fa: Mapped[str] = mapped_column(String(120))
    name_en: Mapped[str] = mapped_column(String(120))
    checks: Mapped[list[dict[str, Any]]] = jsonb_list()  # [{type, count, min_referees, require_manager}]
    price: Mapped[int] = mapped_column(BigInteger)  # whole rials
    sla_days: Mapped[int] = mapped_column(Integer, default=3)
    lang: Mapped[str] = mapped_column(String(4), default="fa")
    status: Mapped[str] = mapped_column(String(16), default="active")  # active | archived


class VerificationRequest(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "verification_requests"
    __table_args__ = (
        Index("ix_requests_panel", "tenant_id", "status", "due_at"),
        Index(
            "uq_requests_external_ref",
            "tenant_id",
            "external_ref",
            unique=True,
            postgresql_where=text("external_ref IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # vrq_…
    subject_id: Mapped[str | None] = mapped_column(ForeignKey("subjects.id"), default=None, index=True)
    requested_by: Mapped[str] = mapped_column(String(80))  # Core user id, or the person for a self-check
    package_id: Mapped[str | None] = mapped_column(String(40), default=None)
    purpose: Mapped[str] = mapped_column(String(32))
    role_title: Mapped[str | None] = mapped_column(String(160), default=None)
    status: Mapped[str] = mapped_column(String(24), default="awaiting_consent")
    due_at: Mapped[datetime | None] = mapped_column(default=None)
    external_ref: Mapped[str | None] = mapped_column(String(120), default=None)
    source: Mapped[str] = mapped_column(String(12), default="employer")  # employer | agent | self
    locale: Mapped[str] = mapped_column(String(4), default="fa")
    candidate_name: Mapped[str | None] = mapped_column(String(200), default=None)  # as the employer typed it
    candidate_contact_enc: Mapped[str | None] = mapped_column(Text, default=None)
    candidate_contact_hmac: Mapped[str | None] = mapped_column(String(64), default=None)
    price_estimate: Mapped[int] = mapped_column(BigInteger, default=0)
    test_mode: Mapped[bool] = mapped_column(default=False)
    invite_expires_at: Mapped[datetime | None] = mapped_column(default=None)
    retention_until: Mapped[datetime | None] = mapped_column(default=None)
    delivered_at: Mapped[datetime | None] = mapped_column(default=None)
    closed_reason: Mapped[str | None] = mapped_column(String(40), default=None)
    fit_warnings: Mapped[list[dict[str, Any]]] = jsonb_list()
    sla_alerted_at: Mapped[datetime | None] = mapped_column(default=None)
    last_reminder_at: Mapped[datetime | None] = mapped_column(default=None)


class Check(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "checks"
    __table_args__ = (Index("ix_checks_request", "request_id", "type"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # chk_…
    request_id: Mapped[str] = mapped_column(ForeignKey("verification_requests.id"))
    subject_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    type: Mapped[str] = mapped_column(String(16))
    method: Mapped[str | None] = mapped_column(String(24), default=None)
    status: Mapped[str] = mapped_column(String(28), default="pending_consent")
    result: Mapped[str | None] = mapped_column(String(20), default=None)
    assurance_level: Mapped[str | None] = mapped_column(String(20), default=None)
    source: Mapped[str | None] = mapped_column(String(120), default=None)  # who answered: provider, university…
    environment: Mapped[str] = mapped_column(String(12), default="production")  # production | sandbox
    evidence_refs: Mapped[list[str]] = jsonb_list()  # ids only: provider txn, document ids
    params: Mapped[dict[str, Any]] = jsonb_dict()  # non-personal: {"min_referees": 3, "slot": 2}
    explanation: Mapped[dict[str, str] | None] = mapped_column(JSONB, default=None)  # {"fa","en"} neutral text
    reason_code: Mapped[str | None] = mapped_column(String(40), default=None)  # why unable_to_verify
    consent_id: Mapped[str | None] = mapped_column(String(40), default=None)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
    expires_at: Mapped[datetime | None] = mapped_column(default=None)
    started_at: Mapped[datetime | None] = mapped_column(default=None)  # the moment cost is metered
    billed_at: Mapped[datetime | None] = mapped_column(default=None)
    price: Mapped[int] = mapped_column(BigInteger, default=0)
    self_initiated: Mapped[bool] = mapped_column(default=False)
    fulfilled_by_credential_id: Mapped[str | None] = mapped_column(String(40), default=None)
    awaiting_since: Mapped[datetime | None] = mapped_column(default=None)
    inputs_complete: Mapped[bool] = mapped_column(default=False)
    attempted_at: Mapped[datetime | None] = mapped_column(
        default=None, index=True
    )  # identity: counts toward 3/24h and 5/month


class CheckConsent(Base, TenantMixin, TimestampMixin):
    """One signed consent: which checks, which text versions, which grant in Core (spec §5)."""

    __tablename__ = "check_consents"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # cns_…
    request_id: Mapped[str] = mapped_column(ForeignKey("verification_requests.id"), index=True)
    subject_id: Mapped[str] = mapped_column(ForeignKey("subjects.id"), index=True)
    check_ids: Mapped[list[str]] = jsonb_list()
    consent_text_versions: Mapped[dict[str, Any]] = (
        jsonb_dict()
    )  # {"identity": {"version": 1, "lang": "fa", "hash": …}}
    snapshot: Mapped[dict[str, Any]] = jsonb_dict()  # exactly what was shown and agreed to
    snapshot_sig: Mapped[str] = mapped_column(String(64))  # HMAC over the snapshot
    core_grant_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    grant_revoke_pending: Mapped[bool] = mapped_column(default=False)
    granted_at: Mapped[datetime] = mapped_column(default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
    revoked_by: Mapped[str | None] = mapped_column(String(24), default=None)  # subject | core | dsr | system
    retention_until: Mapped[datetime | None] = mapped_column(default=None)


class ConsentText(Base, TimestampMixin):
    """A versioned consent text per check type and language; not tenant data (spec §5)."""

    __tablename__ = "consent_texts"
    __table_args__ = (UniqueConstraint("check_type", "lang", "version", name="uq_consent_text"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # cnt_…
    check_type: Mapped[str] = mapped_column(String(16))
    lang: Mapped[str] = mapped_column(String(4))
    version: Mapped[int] = mapped_column(Integer)
    body: Mapped[str] = mapped_column(Text)
    body_hash: Mapped[str] = mapped_column(String(64))
    effective_from: Mapped[datetime] = mapped_column(default=utcnow)
    approved_by: Mapped[str | None] = mapped_column(String(80), default=None)  # legal sign-off


class Claim(Base, TenantMixin, TimestampMixin):
    """A claimed and a verified value of one field of a check, encrypted."""

    __tablename__ = "claims"
    __table_args__ = (UniqueConstraint("check_id", "field", name="uq_claims_field"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # clm_…
    check_id: Mapped[str] = mapped_column(ForeignKey("checks.id"), index=True)
    field: Mapped[str] = mapped_column(String(40))
    claimed_value_enc: Mapped[str | None] = mapped_column(Text, default=None)
    verified_value_enc: Mapped[str | None] = mapped_column(Text, default=None)
    match: Mapped[str | None] = mapped_column(String(12), default=None)  # exact | fuzzy | mismatch
    purge_at: Mapped[datetime | None] = mapped_column(default=None)


class CheckJob(Base, TenantMixin):
    """The queue the checks worker claims from (``FOR UPDATE SKIP LOCKED``). A job exists only for
    a check with an active consent: foreign key plus a trigger that refuses a revoked one."""

    __tablename__ = "check_jobs"
    __table_args__ = (
        Index("ix_check_jobs_due", "not_before", postgresql_where=text("status = 'queued'")),
        UniqueConstraint("idempotency_key", name="uq_check_jobs_idem"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # job_…
    check_id: Mapped[str] = mapped_column(ForeignKey("checks.id"), index=True)
    consent_id: Mapped[str] = mapped_column(ForeignKey("check_consents.id"), index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(12), default="queued")
    not_before: Mapped[datetime] = mapped_column(default=utcnow)
    idempotency_key: Mapped[str] = mapped_column(String(120))  # bound to check id and attempt
    locked_at: Mapped[datetime | None] = mapped_column(default=None)
    locked_by: Mapped[str | None] = mapped_column(String(80), default=None)
    last_error: Mapped[str | None] = mapped_column(String(60), default=None)  # a code, never a message
    deadline_at: Mapped[datetime | None] = mapped_column(default=None)  # transient failures stop here
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ProviderTxn(Base):
    """A call to a provider: result code and cost, no personal data (kept 5 years for audit)."""

    __tablename__ = "provider_txns"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ptx_…
    provider: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(24))
    check_id: Mapped[str | None] = mapped_column(String(40), index=True, default=None)
    result_code: Mapped[str] = mapped_column(String(40))
    cost: Mapped[int] = mapped_column(BigInteger, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    environment: Mapped[str] = mapped_column(String(12), default="production")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Provider(Base):
    __tablename__ = "providers"

    worker_seen_at: Mapped[datetime | None] = mapped_column()

    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    priority: Mapped[int] = mapped_column(Integer, default=100)
    status: Mapped[str] = mapped_column(String(12), default="healthy")  # healthy|degraded|down|disabled
    unit_cost: Mapped[int] = mapped_column(BigInteger, default=0)
    daily_quota: Mapped[int | None] = mapped_column(Integer, default=None)
    used_today: Mapped[int] = mapped_column(Integer, default=0)
    sandbox: Mapped[bool] = mapped_column(default=False)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    open_until: Mapped[datetime | None] = mapped_column(default=None)  # the circuit breaker
    last_latency_ms: Mapped[int | None] = mapped_column(Integer, default=None)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class Upload(Base, TenantMixin, TimestampMixin):
    """A file a person sent to Core ``files`` for a check; the id is Core's, the bytes are not here."""

    __tablename__ = "uploads"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # Core file id
    user_id: Mapped[str] = mapped_column(String(80), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # id_card_front | id_card_back | document | evidence
    check_id: Mapped[str | None] = mapped_column(String(40), index=True, default=None)
    scan: Mapped[str] = mapped_column(String(12), default="pending")
    content_type: Mapped[str] = mapped_column(String(80), default="")
    delete_at: Mapped[datetime | None] = mapped_column(default=None)
    deleted_at: Mapped[datetime | None] = mapped_column(default=None)
